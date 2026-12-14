-- 0002: la capa común de la base.
--
--   1. Funciones de sesión, disparador de auditoría y disparador de bitácora.
--   2. Los procedimientos sis.preparar_tabla y sis.crear_catalogo, que aplican
--      las mismas reglas a toda tabla: auditoría, bitácora, aislamiento entre
--      negocios y permisos de cada usuario.
--   3. Catálogos de esta fase.
--   4. Negocios, sucursales, propiedades, permisos, llaves de cifrado, eventos
--      pendientes, llaves de idempotencia y la bitácora.
--
-- El identificador 00000000-0000-7000-8000-000000000001 es el usuario de sistema.

-- ===========================================================================
-- 1. Funciones de sesión
-- ===========================================================================

-- La API le dice a la base quién opera con variables de sesión. Una variable
-- que ya se usó en la conexión queda como texto vacío al cerrar la
-- transacción, así que vacío y nulo significan lo mismo: no hay valor.
CREATE FUNCTION sis.negocio_actual() RETURNS uuid
    LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('app.id_negocio', true), '')::uuid $$;

CREATE FUNCTION sis.usuario_actual() RETURNS uuid
    LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('app.id_usuario', true), '')::uuid $$;

CREATE FUNCTION sis.origen_actual() RETURNS text
    LANGUAGE sql STABLE
    AS $$ SELECT coalesce(nullif(current_setting('app.origen', true), ''), 'base_de_datos') $$;

-- ---------------------------------------------------------------------------
-- Disparador que llena version y los cuatro campos de auditoría. La
-- aplicación no puede olvidarlos ni falsearlos.
-- ---------------------------------------------------------------------------
CREATE FUNCTION sis.llenar_auditoria() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_usuario uuid := coalesce(sis.usuario_actual(), '00000000-0000-7000-8000-000000000001'::uuid);
    v_ahora   timestamptz := now();
BEGIN
    IF TG_OP = 'INSERT' THEN
        NEW.version := 1;
        NEW.creado_por := v_usuario;
        NEW.creado_en := v_ahora;
        NEW.actualizado_por := v_usuario;
        NEW.actualizado_en := v_ahora;
        RETURN NEW;
    END IF;

    NEW.creado_por := OLD.creado_por;
    NEW.creado_en := OLD.creado_en;
    IF sis.origen_actual() = 'rotacion_llaves' THEN
        -- Volver a cifrar no es un cambio del negocio: no sube la versión ni
        -- cambia quién y cuándo lo modificó por última vez.
        NEW.version := OLD.version;
        NEW.actualizado_por := OLD.actualizado_por;
        NEW.actualizado_en := OLD.actualizado_en;
    ELSE
        NEW.version := OLD.version + 1;
        NEW.actualizado_por := v_usuario;
        NEW.actualizado_en := v_ahora;
    END IF;
    RETURN NEW;
END;
$$;

-- ---------------------------------------------------------------------------
-- La copia que guarda la bitácora nunca incluye hashes ni la llave de
-- rotación envuelta. Los datos cifrados se copian tal cual, cifrados.
-- ---------------------------------------------------------------------------
CREATE FUNCTION aud.sin_secretos(p_valores jsonb) RETURNS jsonb
    LANGUAGE sql IMMUTABLE
    AS $$
    SELECT coalesce(jsonb_object_agg(campo.key, campo.value), '{}'::jsonb)
    FROM jsonb_each(p_valores) AS campo
    WHERE campo.key NOT LIKE 'hash\_%' AND campo.key <> 'llave_envuelta'
$$;

-- ---------------------------------------------------------------------------
-- Disparador genérico de la bitácora: un registro del antes y otro del
-- después, unidos por id_operacion.
--   alta: solo el después. cambio, inactivación o reactivación: los dos.
--   borrado (solo el supervisor): solo el antes.
-- Operaciones: 1 alta, 2 cambio, 3 inactivación, 4 reactivación, 5 borrado.
-- Momentos: 1 antes, 2 después. Estatus: 1 activo, 2 inactivo.
-- ---------------------------------------------------------------------------
CREATE FUNCTION aud.registrar_bitacora() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = pg_catalog, pg_temp
    AS $$
DECLARE
    v_columna_pk   text := 'id_' || substr(TG_TABLE_NAME, 5) || '_pk';
    v_antes        jsonb;
    v_despues      jsonb;
    v_referencia   jsonb;
    v_operacion    smallint;
    v_origen       smallint;
    v_negocio      uuid;
    v_id_operacion uuid := uuidv7();
    v_usuario      uuid := coalesce(sis.usuario_actual(), '00000000-0000-7000-8000-000000000001'::uuid);
    v_dispositivo  uuid := nullif(current_setting('app.id_dispositivo', true), '')::uuid;
    v_peticion     uuid := nullif(current_setting('app.id_peticion', true), '')::uuid;
    v_ip           inet := coalesce(nullif(current_setting('app.direccion_ip', true), '')::inet, inet_client_addr());
    v_ahora        timestamptz := now();
BEGIN
    IF TG_OP <> 'INSERT' THEN
        v_antes := to_jsonb(OLD);
    END IF;
    IF TG_OP <> 'DELETE' THEN
        v_despues := to_jsonb(NEW);
    END IF;
    v_referencia := coalesce(v_despues, v_antes);

    IF TG_OP = 'INSERT' THEN
        v_operacion := 1;
    ELSIF TG_OP = 'DELETE' THEN
        v_operacion := 5;
    ELSIF (v_antes ->> 'id_estatus_fk') = '1' AND (v_despues ->> 'id_estatus_fk') = '2' THEN
        v_operacion := 3;
    ELSIF (v_antes ->> 'id_estatus_fk') = '2' AND (v_despues ->> 'id_estatus_fk') = '1' THEN
        v_operacion := 4;
    ELSE
        v_operacion := 2;
    END IF;

    IF TG_TABLE_NAME = 'sis_negocio' THEN
        v_negocio := (v_referencia ->> 'id_negocio_pk')::uuid;
    ELSE
        v_negocio := (v_referencia ->> 'id_negocio_fk')::uuid;
    END IF;

    SELECT origen.id_origen_operacion_pk INTO v_origen
    FROM cat.cat_origen_operacion AS origen
    WHERE origen.clave = sis.origen_actual();
    IF v_origen IS NULL THEN
        SELECT origen.id_origen_operacion_pk INTO STRICT v_origen
        FROM cat.cat_origen_operacion AS origen
        WHERE origen.clave = 'base_de_datos';
    END IF;

    INSERT INTO aud.aud_bitacora (
        id_bitacora_pk, id_negocio_fk, id_dispositivo_fk, direccion_ip, usuario_bd,
        id_operacion_bitacora_fk, id_origen_operacion_fk, id_momento_bitacora_fk, id_operacion,
        esquema, tabla, id_registro, valores, id_peticion,
        version, creado_por, creado_en, actualizado_por, actualizado_en
    )
    SELECT
        uuidv7(), v_negocio, v_dispositivo, v_ip, session_user,
        v_operacion, v_origen, momento.id, v_id_operacion,
        TG_TABLE_SCHEMA, TG_TABLE_NAME, v_referencia ->> v_columna_pk, aud.sin_secretos(momento.valores), v_peticion,
        1, v_usuario, v_ahora, v_usuario, v_ahora
    FROM (VALUES (1::smallint, v_antes), (2::smallint, v_despues)) AS momento (id, valores)
    WHERE momento.valores IS NOT NULL
    ORDER BY momento.id;

    RETURN NULL;
END;
$$;

-- ===========================================================================
-- 2. Procedimientos que aplican las reglas comunes a una tabla
-- ===========================================================================

-- Deja lista una tabla recién creada:
--   * disparador de auditoría y disparador de bitácora;
--   * permisos de companion_escritura: lectura en cat y aud; lectura,
--     inserción y actualización en sis y ope. Nunca DELETE ni TRUNCATE;
--   * si la tabla tiene id_negocio_fk, aislamiento entre negocios activado y
--     forzado;
--   * si p_baja_a_dispositivos es verdadero, companion_lectura puede leer sus
--     columnas, salvo las cifradas, las huellas, los hashes y las llaves.
CREATE PROCEDURE sis.preparar_tabla(p_esquema text, p_tabla text, p_baja_a_dispositivos boolean DEFAULT false)
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_corta       text := substr(p_tabla, 5);
    v_con_negocio boolean;
    v_columnas    text;
BEGIN
    IF p_tabla <> 'aud_bitacora' THEN
        EXECUTE format(
            'CREATE TRIGGER %I BEFORE INSERT OR UPDATE ON %I.%I FOR EACH ROW EXECUTE FUNCTION sis.llenar_auditoria()',
            v_corta || '_auditoria', p_esquema, p_tabla);
        EXECUTE format(
            'CREATE TRIGGER %I AFTER INSERT OR UPDATE OR DELETE ON %I.%I FOR EACH ROW EXECUTE FUNCTION aud.registrar_bitacora()',
            v_corta || '_bitacora', p_esquema, p_tabla);
    END IF;

    IF p_esquema IN ('cat', 'aud') THEN
        EXECUTE format('GRANT SELECT ON %I.%I TO companion_escritura', p_esquema, p_tabla);
    ELSE
        EXECUTE format('GRANT SELECT, INSERT, UPDATE ON %I.%I TO companion_escritura', p_esquema, p_tabla);
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = p_esquema AND table_name = p_tabla AND column_name = 'id_negocio_fk'
    ) INTO v_con_negocio;

    IF v_con_negocio THEN
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY', p_esquema, p_tabla);
        EXECUTE format('ALTER TABLE %I.%I FORCE ROW LEVEL SECURITY', p_esquema, p_tabla);
        IF p_tabla = 'aud_bitacora' THEN
            EXECUTE format(
                'CREATE POLICY aislamiento_negocio ON %I.%I FOR SELECT TO companion_escritura '
                'USING (id_negocio_fk = sis.negocio_actual())', p_esquema, p_tabla);
        ELSE
            EXECUTE format(
                'CREATE POLICY aislamiento_negocio ON %I.%I TO companion_escritura '
                'USING (id_negocio_fk = sis.negocio_actual()) '
                'WITH CHECK (id_negocio_fk = sis.negocio_actual())', p_esquema, p_tabla);
        END IF;
        -- El supervisor es dueño de las tablas; con el aislamiento forzado
        -- necesita su propia política para poder dar mantenimiento.
        EXECUTE format(
            'CREATE POLICY supervision ON %I.%I TO companion_supervisor USING (true) WITH CHECK (true)',
            p_esquema, p_tabla);
        IF p_baja_a_dispositivos THEN
            EXECUTE format(
                'CREATE POLICY lectura_replicacion ON %I.%I FOR SELECT TO companion_lectura USING (true)',
                p_esquema, p_tabla);
        END IF;
    END IF;

    IF p_baja_a_dispositivos THEN
        SELECT string_agg(quote_ident(column_name), ', ' ORDER BY ordinal_position) INTO v_columnas
        FROM information_schema.columns
        WHERE table_schema = p_esquema AND table_name = p_tabla
          AND column_name NOT LIKE '%\_cifrado'
          AND column_name NOT LIKE '%\_huella'
          AND column_name NOT LIKE 'hash\_%'
          AND column_name NOT IN ('id_llave_cifrado_fk', 'llave_envuelta');
        EXECUTE format('GRANT SELECT (%s) ON %I.%I TO companion_lectura', v_columnas, p_esquema, p_tabla);
    END IF;
END;
$$;

-- Crea un catálogo con la forma estándar de cat: llave smallint con valores
-- fijos, clave única y nombre. p_columnas_extra agrega columnas propias y
-- debe terminar en coma.
CREATE PROCEDURE sis.crear_catalogo(p_nombre text, p_columnas_extra text DEFAULT '')
    LANGUAGE plpgsql
    AS $$
BEGIN
    EXECUTE format(
        $ddl$
        CREATE TABLE cat.%1$I (
            %2$I             smallint      NOT NULL,
            clave            varchar(40)   NOT NULL,
            nombre           varchar(80)   NOT NULL,
            %3$s
            id_estatus_fk    smallint      NOT NULL DEFAULT 1,
            version          integer       NOT NULL,
            creado_por       uuid          NOT NULL,
            creado_en        timestamptz   NOT NULL,
            actualizado_por  uuid          NOT NULL,
            actualizado_en   timestamptz   NOT NULL,
            CONSTRAINT %4$I PRIMARY KEY (%2$I),
            CONSTRAINT %5$I UNIQUE (clave),
            CONSTRAINT %6$I FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
            CONSTRAINT %7$I FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
            CONSTRAINT %8$I FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
        )
        $ddl$,
        'cat_' || p_nombre, 'id_' || p_nombre || '_pk', p_columnas_extra,
        p_nombre || '_pk', p_nombre || '_uq1', p_nombre || '_fk1', p_nombre || '_fk2', p_nombre || '_fk3');
    CALL sis.preparar_tabla('cat', 'cat_' || p_nombre, true);
END;
$$;

-- ===========================================================================
-- 3. Catálogos de esta fase (todavía sin filas)
-- ===========================================================================
CALL sis.crear_catalogo('operacion_bitacora');
CALL sis.crear_catalogo('origen_operacion');
CALL sis.crear_catalogo('momento_bitacora');
CALL sis.crear_catalogo('tipo_negocio');
CALL sis.crear_catalogo('moneda', 'simbolo varchar(5) NOT NULL, decimales smallint NOT NULL,');
CALL sis.crear_catalogo('zona_horaria');
CALL sis.crear_catalogo('modulo');
CALL sis.crear_catalogo('accion');
CALL sis.crear_catalogo('estado_rotacion');
CALL sis.crear_catalogo('tipo_dato');
CALL sis.crear_catalogo('tipo_evento');
CALL sis.crear_catalogo('resultado_operacion');
CALL sis.crear_catalogo('estado_evento');

-- ===========================================================================
-- 4. Tablas de sis y la bitácora
-- ===========================================================================

-- El negocio que contrata Mitsu. Tabla global. Inactivo significa suspendido.
CREATE TABLE sis.sis_negocio (
    id_negocio_pk        uuid          NOT NULL,
    nombre               varchar(150)  NOT NULL,
    id_tipo_negocio_fk   smallint      NOT NULL,
    id_moneda_fk         smallint      NOT NULL,
    id_zona_horaria_fk   smallint      NOT NULL,
    id_estatus_fk        smallint      NOT NULL DEFAULT 1,
    version              integer       NOT NULL,
    creado_por           uuid          NOT NULL,
    creado_en            timestamptz   NOT NULL,
    actualizado_por      uuid          NOT NULL,
    actualizado_en       timestamptz   NOT NULL,
    CONSTRAINT negocio_pk  PRIMARY KEY (id_negocio_pk),
    CONSTRAINT negocio_fk1 FOREIGN KEY (id_tipo_negocio_fk) REFERENCES cat.cat_tipo_negocio (id_tipo_negocio_pk),
    CONSTRAINT negocio_fk2 FOREIGN KEY (id_moneda_fk)       REFERENCES cat.cat_moneda (id_moneda_pk),
    CONSTRAINT negocio_fk3 FOREIGN KEY (id_zona_horaria_fk) REFERENCES cat.cat_zona_horaria (id_zona_horaria_pk),
    CONSTRAINT negocio_fk4 FOREIGN KEY (id_estatus_fk)      REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT negocio_fk5 FOREIGN KEY (creado_por)         REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT negocio_fk6 FOREIGN KEY (actualizado_por)    REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_negocio', true);

-- Sucursal. También es el almacén.
CREATE TABLE sis.sis_sucursal (
    id_sucursal_pk       uuid          NOT NULL,
    id_negocio_fk        uuid          NOT NULL,
    nombre               varchar(150)  NOT NULL,
    clave                varchar(20)   NOT NULL,
    direccion            text,
    telefono             varchar(16),
    id_zona_horaria_fk   smallint      NOT NULL,
    id_estatus_fk        smallint      NOT NULL DEFAULT 1,
    version              integer       NOT NULL,
    creado_por           uuid          NOT NULL,
    creado_en            timestamptz   NOT NULL,
    actualizado_por      uuid          NOT NULL,
    actualizado_en       timestamptz   NOT NULL,
    CONSTRAINT sucursal_pk  PRIMARY KEY (id_sucursal_pk),
    CONSTRAINT sucursal_uq1 UNIQUE (id_negocio_fk, clave),
    CONSTRAINT sucursal_fk1 FOREIGN KEY (id_negocio_fk)      REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT sucursal_fk2 FOREIGN KEY (id_zona_horaria_fk) REFERENCES cat.cat_zona_horaria (id_zona_horaria_pk),
    CONSTRAINT sucursal_fk3 FOREIGN KEY (id_estatus_fk)      REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT sucursal_fk4 FOREIGN KEY (creado_por)         REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT sucursal_fk5 FOREIGN KEY (actualizado_por)    REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_sucursal', true);

-- Definición de cada propiedad configurable. Tabla global. Nunca guarda un
-- secreto: los secretos van en variables de entorno.
CREATE TABLE sis.sis_propiedad (
    id_propiedad_pk      uuid          NOT NULL,
    clave                varchar(60)   NOT NULL,
    nombre               varchar(120)  NOT NULL,
    descripcion          text,
    id_tipo_dato_fk      smallint      NOT NULL,
    valor_predeterminado varchar(200)  NOT NULL,
    es_por_negocio       boolean       NOT NULL,
    id_estatus_fk        smallint      NOT NULL DEFAULT 1,
    version              integer       NOT NULL,
    creado_por           uuid          NOT NULL,
    creado_en            timestamptz   NOT NULL,
    actualizado_por      uuid          NOT NULL,
    actualizado_en       timestamptz   NOT NULL,
    CONSTRAINT propiedad_pk  PRIMARY KEY (id_propiedad_pk),
    CONSTRAINT propiedad_uq1 UNIQUE (clave),
    CONSTRAINT propiedad_fk1 FOREIGN KEY (id_tipo_dato_fk) REFERENCES cat.cat_tipo_dato (id_tipo_dato_pk),
    CONSTRAINT propiedad_fk2 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT propiedad_fk3 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT propiedad_fk4 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_propiedad', true);

-- Valor que un negocio le da a una propiedad. Sin fila, vale el predeterminado.
CREATE TABLE sis.sis_propiedad_negocio (
    id_propiedad_negocio_pk uuid         NOT NULL,
    id_negocio_fk           uuid         NOT NULL,
    id_propiedad_fk         uuid         NOT NULL,
    valor                   varchar(200) NOT NULL,
    id_estatus_fk           smallint     NOT NULL DEFAULT 1,
    version                 integer      NOT NULL,
    creado_por              uuid         NOT NULL,
    creado_en               timestamptz  NOT NULL,
    actualizado_por         uuid         NOT NULL,
    actualizado_en          timestamptz  NOT NULL,
    CONSTRAINT propiedad_negocio_pk  PRIMARY KEY (id_propiedad_negocio_pk),
    CONSTRAINT propiedad_negocio_uq1 UNIQUE (id_negocio_fk, id_propiedad_fk),
    CONSTRAINT propiedad_negocio_fk1 FOREIGN KEY (id_negocio_fk)   REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT propiedad_negocio_fk2 FOREIGN KEY (id_propiedad_fk) REFERENCES sis.sis_propiedad (id_propiedad_pk),
    CONSTRAINT propiedad_negocio_fk3 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT propiedad_negocio_fk4 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT propiedad_negocio_fk5 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_propiedad_negocio', true);

-- Cada permiso que existe. Tabla global, cargada desde lo que declara cada
-- módulo. Su clave se arma con sus tres partes: modulo.recurso.accion.
CREATE TABLE sis.sis_permiso (
    id_permiso_pk    uuid          NOT NULL,
    id_modulo_fk     smallint      NOT NULL,
    recurso          varchar(60)   NOT NULL,
    id_accion_fk     smallint      NOT NULL,
    descripcion      varchar(200)  NOT NULL,
    id_estatus_fk    smallint      NOT NULL DEFAULT 1,
    version          integer       NOT NULL,
    creado_por       uuid          NOT NULL,
    creado_en        timestamptz   NOT NULL,
    actualizado_por  uuid          NOT NULL,
    actualizado_en   timestamptz   NOT NULL,
    CONSTRAINT permiso_pk  PRIMARY KEY (id_permiso_pk),
    CONSTRAINT permiso_uq1 UNIQUE (id_modulo_fk, recurso, id_accion_fk),
    CONSTRAINT permiso_fk1 FOREIGN KEY (id_modulo_fk)    REFERENCES cat.cat_modulo (id_modulo_pk),
    CONSTRAINT permiso_fk2 FOREIGN KEY (id_accion_fk)    REFERENCES cat.cat_accion (id_accion_pk),
    CONSTRAINT permiso_fk3 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT permiso_fk4 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT permiso_fk5 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_permiso');

-- Las llaves de rotación, que dan la segunda capa de cifrado. Se guardan
-- envueltas con la llave maestra, que solo vive en variables de entorno.
-- Activa es la vigente; inactiva es una retirada, que se conserva para leer
-- las copias antiguas de la bitácora.
CREATE TABLE sis.sis_llave_cifrado (
    id_llave_cifrado_pk  uuid         NOT NULL,
    numero               integer      NOT NULL,
    llave_envuelta       bytea        NOT NULL,
    activada_en          timestamptz  NOT NULL,
    retirada_en          timestamptz,
    id_estatus_fk        smallint     NOT NULL DEFAULT 1,
    version              integer      NOT NULL,
    creado_por           uuid         NOT NULL,
    creado_en            timestamptz  NOT NULL,
    actualizado_por      uuid         NOT NULL,
    actualizado_en       timestamptz  NOT NULL,
    CONSTRAINT llave_cifrado_pk  PRIMARY KEY (id_llave_cifrado_pk),
    CONSTRAINT llave_cifrado_uq1 UNIQUE (numero),
    CONSTRAINT llave_cifrado_fk1 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT llave_cifrado_fk2 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT llave_cifrado_fk3 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_llave_cifrado');

ALTER TABLE sis.sis_usuario
    ADD CONSTRAINT usuario_fk1 FOREIGN KEY (id_llave_cifrado_fk) REFERENCES sis.sis_llave_cifrado (id_llave_cifrado_pk);

-- Cada rotación, con su avance. Tabla global.
CREATE TABLE sis.sis_rotacion_llave (
    id_rotacion_llave_pk          uuid         NOT NULL,
    id_llave_cifrado_anterior_fk  uuid         NOT NULL,
    id_llave_cifrado_nueva_fk     uuid         NOT NULL,
    id_estado_rotacion_fk         smallint     NOT NULL,
    iniciada_en                   timestamptz  NOT NULL,
    terminada_en                  timestamptz,
    registros_procesados          integer      NOT NULL,
    ultimo_error                  text,
    id_estatus_fk                 smallint     NOT NULL DEFAULT 1,
    version                       integer      NOT NULL,
    creado_por                    uuid         NOT NULL,
    creado_en                     timestamptz  NOT NULL,
    actualizado_por               uuid         NOT NULL,
    actualizado_en                timestamptz  NOT NULL,
    CONSTRAINT rotacion_llave_pk  PRIMARY KEY (id_rotacion_llave_pk),
    CONSTRAINT rotacion_llave_fk1 FOREIGN KEY (id_llave_cifrado_anterior_fk) REFERENCES sis.sis_llave_cifrado (id_llave_cifrado_pk),
    CONSTRAINT rotacion_llave_fk2 FOREIGN KEY (id_llave_cifrado_nueva_fk)    REFERENCES sis.sis_llave_cifrado (id_llave_cifrado_pk),
    CONSTRAINT rotacion_llave_fk3 FOREIGN KEY (id_estado_rotacion_fk)        REFERENCES cat.cat_estado_rotacion (id_estado_rotacion_pk),
    CONSTRAINT rotacion_llave_fk4 FOREIGN KEY (id_estatus_fk)                REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT rotacion_llave_fk5 FOREIGN KEY (creado_por)                   REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT rotacion_llave_fk6 FOREIGN KEY (actualizado_por)              REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_rotacion_llave');

-- Eventos por publicar, escritos en la misma transacción que el cambio que
-- los originó. El contenido nunca lleva un dato sensible: solo identificadores.
CREATE TABLE sis.sis_evento_pendiente (
    id_evento_pendiente_pk  uuid         NOT NULL,
    id_negocio_fk           uuid         NOT NULL,
    id_tipo_evento_fk       smallint     NOT NULL,
    id_registro_origen      uuid         NOT NULL,
    contenido               jsonb        NOT NULL,
    ocurrido_en             timestamptz  NOT NULL,
    id_estado_evento_fk     smallint     NOT NULL,
    intentos                integer      NOT NULL,
    ultimo_error            text,
    publicado_en            timestamptz,
    id_estatus_fk           smallint     NOT NULL DEFAULT 1,
    version                 integer      NOT NULL,
    creado_por              uuid         NOT NULL,
    creado_en               timestamptz  NOT NULL,
    actualizado_por         uuid         NOT NULL,
    actualizado_en          timestamptz  NOT NULL,
    CONSTRAINT evento_pendiente_pk  PRIMARY KEY (id_evento_pendiente_pk),
    CONSTRAINT evento_pendiente_fk1 FOREIGN KEY (id_negocio_fk)       REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT evento_pendiente_fk2 FOREIGN KEY (id_tipo_evento_fk)   REFERENCES cat.cat_tipo_evento (id_tipo_evento_pk),
    CONSTRAINT evento_pendiente_fk3 FOREIGN KEY (id_estado_evento_fk) REFERENCES cat.cat_estado_evento (id_estado_evento_pk),
    CONSTRAINT evento_pendiente_fk4 FOREIGN KEY (id_estatus_fk)       REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT evento_pendiente_fk5 FOREIGN KEY (creado_por)          REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT evento_pendiente_fk6 FOREIGN KEY (actualizado_por)     REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_evento_pendiente');

-- Cada operación recibida con su resultado. Reenviarla devuelve lo mismo sin
-- repetirla. La llave foránea de id_dispositivo_fk se agrega cuando exista
-- sis_dispositivo.
CREATE TABLE sis.sis_llave_idempotencia (
    id_llave_idempotencia_pk    uuid          NOT NULL,
    id_negocio_fk               uuid          NOT NULL,
    llave                       varchar(100)  NOT NULL,
    id_origen_operacion_fk      smallint      NOT NULL,
    id_dispositivo_fk           uuid,
    recurso                     varchar(80)   NOT NULL,
    id_registro                 uuid,
    hash_peticion               char(64)      NOT NULL,
    id_resultado_operacion_fk   smallint      NOT NULL,
    motivo_rechazo              text,
    respuesta                   jsonb,
    id_estatus_fk               smallint      NOT NULL DEFAULT 1,
    version                     integer       NOT NULL,
    creado_por                  uuid          NOT NULL,
    creado_en                   timestamptz   NOT NULL,
    actualizado_por             uuid          NOT NULL,
    actualizado_en              timestamptz   NOT NULL,
    CONSTRAINT llave_idempotencia_pk  PRIMARY KEY (id_llave_idempotencia_pk),
    CONSTRAINT llave_idempotencia_uq1 UNIQUE (id_negocio_fk, llave),
    CONSTRAINT llave_idempotencia_fk1 FOREIGN KEY (id_negocio_fk)             REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT llave_idempotencia_fk2 FOREIGN KEY (id_origen_operacion_fk)    REFERENCES cat.cat_origen_operacion (id_origen_operacion_pk),
    CONSTRAINT llave_idempotencia_fk4 FOREIGN KEY (id_resultado_operacion_fk) REFERENCES cat.cat_resultado_operacion (id_resultado_operacion_pk),
    CONSTRAINT llave_idempotencia_fk5 FOREIGN KEY (id_estatus_fk)             REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT llave_idempotencia_fk6 FOREIGN KEY (creado_por)                REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT llave_idempotencia_fk7 FOREIGN KEY (actualizado_por)           REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_llave_idempotencia');

-- La bitácora. La escribe la base con un disparador y nadie la modifica: la
-- API solo puede leerla. No lleva id_estatus_fk porque nunca cambia. La llave
-- foránea de id_dispositivo_fk se agrega cuando exista sis_dispositivo.
CREATE TABLE aud.aud_bitacora (
    id_bitacora_pk            uuid          NOT NULL,
    id_negocio_fk             uuid,
    id_dispositivo_fk         uuid,
    direccion_ip              inet,
    usuario_bd                varchar(63)   NOT NULL,
    id_operacion_bitacora_fk  smallint      NOT NULL,
    id_origen_operacion_fk    smallint      NOT NULL,
    id_momento_bitacora_fk    smallint      NOT NULL,
    id_operacion              uuid          NOT NULL,
    esquema                   varchar(10)   NOT NULL,
    tabla                     varchar(63)   NOT NULL,
    id_registro               varchar(36),
    valores                   jsonb         NOT NULL,
    id_peticion               uuid,
    version                   integer       NOT NULL,
    creado_por                uuid          NOT NULL,
    creado_en                 timestamptz   NOT NULL,
    actualizado_por           uuid          NOT NULL,
    actualizado_en            timestamptz   NOT NULL,
    CONSTRAINT bitacora_pk  PRIMARY KEY (id_bitacora_pk),
    CONSTRAINT bitacora_fk1 FOREIGN KEY (id_negocio_fk)            REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT bitacora_fk3 FOREIGN KEY (id_operacion_bitacora_fk) REFERENCES cat.cat_operacion_bitacora (id_operacion_bitacora_pk),
    CONSTRAINT bitacora_fk4 FOREIGN KEY (id_origen_operacion_fk)   REFERENCES cat.cat_origen_operacion (id_origen_operacion_pk),
    CONSTRAINT bitacora_fk5 FOREIGN KEY (id_momento_bitacora_fk)   REFERENCES cat.cat_momento_bitacora (id_momento_bitacora_pk),
    CONSTRAINT bitacora_fk6 FOREIGN KEY (creado_por)               REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT bitacora_fk7 FOREIGN KEY (actualizado_por)          REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('aud', 'aud_bitacora');

-- Las tres tablas de la migración 0001 reciben ahora sus disparadores.
CALL sis.preparar_tabla('cat', 'cat_estatus');
CALL sis.preparar_tabla('sis', 'sis_usuario');
CALL sis.preparar_tabla('sis', 'sis_migracion');

-- ===========================================================================
-- 5. Valores iniciales
-- ===========================================================================

-- El disparador de la bitácora consulta estos tres catálogos, así que su
-- propia carga inicial no puede pasar por él.
ALTER TABLE cat.cat_operacion_bitacora DISABLE TRIGGER operacion_bitacora_bitacora;
ALTER TABLE cat.cat_origen_operacion DISABLE TRIGGER origen_operacion_bitacora;
ALTER TABLE cat.cat_momento_bitacora DISABLE TRIGGER momento_bitacora_bitacora;

INSERT INTO cat.cat_operacion_bitacora (id_operacion_bitacora_pk, clave, nombre) VALUES
    (1, 'alta', 'Alta'),
    (2, 'cambio', 'Cambio'),
    (3, 'inactivacion', 'Inactivación'),
    (4, 'reactivacion', 'Reactivación'),
    (5, 'borrado', 'Borrado'),
    (6, 'inicio_sesion', 'Inicio de sesión'),
    (7, 'acceso_rechazado', 'Acceso rechazado');

INSERT INTO cat.cat_origen_operacion (id_origen_operacion_pk, clave, nombre) VALUES
    (1, 'api', 'API'),
    (2, 'sincronizacion', 'Sincronización'),
    (3, 'sistema', 'Sistema'),
    (4, 'base_de_datos', 'Base de datos'),
    (5, 'rotacion_llaves', 'Rotación de llaves');

INSERT INTO cat.cat_momento_bitacora (id_momento_bitacora_pk, clave, nombre) VALUES
    (1, 'antes', 'Antes'),
    (2, 'despues', 'Después');

ALTER TABLE cat.cat_operacion_bitacora ENABLE TRIGGER operacion_bitacora_bitacora;
ALTER TABLE cat.cat_origen_operacion ENABLE TRIGGER origen_operacion_bitacora;
ALTER TABLE cat.cat_momento_bitacora ENABLE TRIGGER momento_bitacora_bitacora;

INSERT INTO cat.cat_tipo_negocio (id_tipo_negocio_pk, clave, nombre) VALUES
    (1, 'papeleria', 'Papelería'),
    (2, 'ferreteria', 'Ferretería'),
    (3, 'abarrotes', 'Abarrotes'),
    (4, 'restaurante', 'Restaurante'),
    (5, 'otro', 'Otro');

INSERT INTO cat.cat_moneda (id_moneda_pk, clave, nombre, simbolo, decimales) VALUES
    (1, 'mxn', 'Peso mexicano', '$', 2);

-- La clave es el identificador de la zona tal como lo conocen los sistemas,
-- por eso conserva sus mayúsculas.
INSERT INTO cat.cat_zona_horaria (id_zona_horaria_pk, clave, nombre) VALUES
    (1, 'America/Mexico_City', 'Centro (Ciudad de México)'),
    (2, 'America/Monterrey', 'Centro (Monterrey)'),
    (3, 'America/Merida', 'Centro (Mérida)'),
    (4, 'America/Cancun', 'Sureste (Cancún)'),
    (5, 'America/Chihuahua', 'Chihuahua'),
    (6, 'America/Mazatlan', 'Pacífico (Mazatlán)'),
    (7, 'America/Hermosillo', 'Sonora (Hermosillo)'),
    (8, 'America/Tijuana', 'Noroeste (Tijuana)'),
    (9, 'America/Ciudad_Juarez', 'Frontera norte (Ciudad Juárez)'),
    (10, 'America/Matamoros', 'Frontera norte (Matamoros)');

INSERT INTO cat.cat_modulo (id_modulo_pk, clave, nombre) VALUES
    (1, 'acceso', 'Usuarios, roles y dispositivos'),
    (2, 'organizacion', 'Negocio, sucursales y propiedades'),
    (3, 'suscripciones', 'Suscripción'),
    (4, 'catalogo', 'Catálogo'),
    (5, 'inventario', 'Inventario'),
    (6, 'compras', 'Compras'),
    (7, 'ventas', 'Ventas'),
    (8, 'caja', 'Caja'),
    (9, 'clientes', 'Clientes'),
    (10, 'cotizaciones_pedidos', 'Cotizaciones y pedidos'),
    (11, 'empleados', 'Empleados'),
    (12, 'comisiones', 'Comisiones'),
    (13, 'finanzas', 'Finanzas'),
    (14, 'mensajeria', 'Tickets por WhatsApp'),
    (15, 'auditoria', 'Bitácora'),
    (16, 'sincronizacion', 'Sincronización');

INSERT INTO cat.cat_accion (id_accion_pk, clave, nombre) VALUES
    (1, 'ver', 'Ver'),
    (2, 'crear', 'Crear'),
    (3, 'editar', 'Editar'),
    (4, 'inactivar', 'Inactivar'),
    (5, 'cancelar', 'Cancelar'),
    (6, 'abrir', 'Abrir'),
    (7, 'cerrar', 'Cerrar'),
    (8, 'aplicar', 'Aplicar'),
    (9, 'configurar', 'Configurar'),
    (10, 'enviar', 'Enviar');

INSERT INTO cat.cat_estado_rotacion (id_estado_rotacion_pk, clave, nombre) VALUES
    (1, 'en_proceso', 'En proceso'),
    (2, 'completada', 'Completada'),
    (3, 'fallida', 'Fallida');

INSERT INTO cat.cat_tipo_dato (id_tipo_dato_pk, clave, nombre) VALUES
    (1, 'texto', 'Texto'),
    (2, 'entero', 'Entero'),
    (3, 'decimal', 'Decimal'),
    (4, 'booleano', 'Booleano');

INSERT INTO cat.cat_tipo_evento (id_tipo_evento_pk, clave, nombre) VALUES
    (1, 'venta.completada', 'Venta completada');

INSERT INTO cat.cat_resultado_operacion (id_resultado_operacion_pk, clave, nombre) VALUES
    (1, 'aceptada', 'Aceptada'),
    (2, 'rechazada', 'Rechazada');

INSERT INTO cat.cat_estado_evento (id_estado_evento_pk, clave, nombre) VALUES
    (1, 'pendiente', 'Pendiente'),
    (2, 'publicado', 'Publicado'),
    (3, 'fallido', 'Fallido');

-- Propiedades iniciales. Los booleanos se guardan como 'si' o 'no'.
INSERT INTO sis.sis_propiedad
    (id_propiedad_pk, clave, nombre, descripcion, id_tipo_dato_fk, valor_predeterminado, es_por_negocio)
VALUES
    (uuidv7(), 'precios_incluyen_impuesto', 'Los precios incluyen impuesto',
     'Si el precio capturado en el catálogo ya trae el impuesto incluido.', 4, 'si', true),
    (uuidv7(), 'permite_venta_sin_existencia', 'Permite vender sin existencia',
     'Si se puede vender un producto cuya existencia no alcanza.', 4, 'si', true),
    (uuidv7(), 'ventas_recientes_en_dispositivo', 'Ventas recientes en cada dispositivo',
     'Cuántas ventas recientes baja cada dispositivo para consultarlas sin conexión.', 2, '200', true),
    (uuidv7(), 'limite_diario_tickets_whatsapp', 'Límite diario de tickets por WhatsApp',
     'Cuántos tickets puede enviar un negocio por día desde su cuenta de WhatsApp.', 2, '100', true),
    (uuidv7(), 'dias_rotacion_llave_cifrado', 'Días entre rotaciones de la llave de cifrado',
     'Cada cuántos días se rota la llave que da la segunda capa de cifrado. Es de la plataforma.', 2, '90', false);
