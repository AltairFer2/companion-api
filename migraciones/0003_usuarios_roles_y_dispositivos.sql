-- 0003: acceso. Roles y permisos, pertenencia a un negocio, identidades de
-- Firebase, invitaciones, dispositivos, sesiones y PIN de cajeros.

CALL sis.crear_catalogo('plataforma');
CALL sis.crear_catalogo('metodo_autenticacion');
CALL sis.crear_catalogo('proveedor_identidad');

INSERT INTO cat.cat_plataforma (id_plataforma_pk, clave, nombre) VALUES
    (1, 'android', 'Android'),
    (2, 'windows', 'Windows'),
    (3, 'web', 'Web');

INSERT INTO cat.cat_metodo_autenticacion (id_metodo_autenticacion_pk, clave, nombre) VALUES
    (1, 'google', 'Google'),
    (2, 'pin', 'PIN');

INSERT INTO cat.cat_proveedor_identidad (id_proveedor_identidad_pk, clave, nombre) VALUES
    (1, 'google', 'Google');

-- Regla de permisos de un negocio. Los roles de sistema son los seis con los
-- que nace cada negocio.
CREATE TABLE sis.sis_rol (
    id_rol_pk        uuid          NOT NULL,
    id_negocio_fk    uuid          NOT NULL,
    nombre           varchar(80)   NOT NULL,
    descripcion      varchar(200),
    es_de_sistema    boolean       NOT NULL,
    id_estatus_fk    smallint      NOT NULL DEFAULT 1,
    version          integer       NOT NULL,
    creado_por       uuid          NOT NULL,
    creado_en        timestamptz   NOT NULL,
    actualizado_por  uuid          NOT NULL,
    actualizado_en   timestamptz   NOT NULL,
    CONSTRAINT rol_pk  PRIMARY KEY (id_rol_pk),
    CONSTRAINT rol_uq1 UNIQUE (id_negocio_fk, nombre),
    CONSTRAINT rol_fk1 FOREIGN KEY (id_negocio_fk)   REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT rol_fk2 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT rol_fk3 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT rol_fk4 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_rol');

-- Permisos que otorga un rol. Quitar un permiso inactiva la fila.
CREATE TABLE sis.sis_rol_permiso (
    id_rol_permiso_pk  uuid         NOT NULL,
    id_negocio_fk      uuid         NOT NULL,
    id_rol_fk          uuid         NOT NULL,
    id_permiso_fk      uuid         NOT NULL,
    id_estatus_fk      smallint     NOT NULL DEFAULT 1,
    version            integer      NOT NULL,
    creado_por         uuid         NOT NULL,
    creado_en          timestamptz  NOT NULL,
    actualizado_por    uuid         NOT NULL,
    actualizado_en     timestamptz  NOT NULL,
    CONSTRAINT rol_permiso_pk  PRIMARY KEY (id_rol_permiso_pk),
    CONSTRAINT rol_permiso_uq1 UNIQUE (id_rol_fk, id_permiso_fk),
    CONSTRAINT rol_permiso_fk1 FOREIGN KEY (id_negocio_fk)   REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT rol_permiso_fk2 FOREIGN KEY (id_rol_fk)       REFERENCES sis.sis_rol (id_rol_pk),
    CONSTRAINT rol_permiso_fk3 FOREIGN KEY (id_permiso_fk)   REFERENCES sis.sis_permiso (id_permiso_pk),
    CONSTRAINT rol_permiso_fk4 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT rol_permiso_fk5 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT rol_permiso_fk6 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_rol_permiso');

-- Pertenencia de una persona a un negocio, con su rol. Un solo rol por
-- persona y negocio. Inactiva significa acceso revocado.
CREATE TABLE sis.sis_usuario_negocio (
    id_usuario_negocio_pk  uuid         NOT NULL,
    id_usuario_fk          uuid         NOT NULL,
    id_negocio_fk          uuid         NOT NULL,
    id_rol_fk              uuid         NOT NULL,
    es_propietario         boolean      NOT NULL,
    todas_las_sucursales   boolean      NOT NULL,
    ingreso_en             timestamptz  NOT NULL,
    id_estatus_fk          smallint     NOT NULL DEFAULT 1,
    version                integer      NOT NULL,
    creado_por             uuid         NOT NULL,
    creado_en              timestamptz  NOT NULL,
    actualizado_por        uuid         NOT NULL,
    actualizado_en         timestamptz  NOT NULL,
    CONSTRAINT usuario_negocio_pk  PRIMARY KEY (id_usuario_negocio_pk),
    CONSTRAINT usuario_negocio_uq1 UNIQUE (id_usuario_fk, id_negocio_fk),
    CONSTRAINT usuario_negocio_fk1 FOREIGN KEY (id_usuario_fk)   REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT usuario_negocio_fk2 FOREIGN KEY (id_negocio_fk)   REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT usuario_negocio_fk3 FOREIGN KEY (id_rol_fk)       REFERENCES sis.sis_rol (id_rol_pk),
    CONSTRAINT usuario_negocio_fk4 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT usuario_negocio_fk5 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT usuario_negocio_fk6 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_usuario_negocio');

-- Al iniciar sesión todavía no se sabe a qué negocio entra la persona: debe
-- poder ver sus propias pertenencias. Escribir sigue limitado al negocio de
-- la transacción.
DROP POLICY aislamiento_negocio ON sis.sis_usuario_negocio;
CREATE POLICY aislamiento_negocio ON sis.sis_usuario_negocio
    TO companion_escritura
    USING (id_negocio_fk = sis.negocio_actual() OR id_usuario_fk = sis.usuario_actual())
    WITH CHECK (id_negocio_fk = sis.negocio_actual());

-- Sucursales a las que entra una persona, cuando no son todas.
CREATE TABLE sis.sis_usuario_sucursal (
    id_usuario_sucursal_pk  uuid         NOT NULL,
    id_negocio_fk           uuid         NOT NULL,
    id_usuario_negocio_fk   uuid         NOT NULL,
    id_sucursal_fk          uuid         NOT NULL,
    id_estatus_fk           smallint     NOT NULL DEFAULT 1,
    version                 integer      NOT NULL,
    creado_por              uuid         NOT NULL,
    creado_en               timestamptz  NOT NULL,
    actualizado_por         uuid         NOT NULL,
    actualizado_en          timestamptz  NOT NULL,
    CONSTRAINT usuario_sucursal_pk  PRIMARY KEY (id_usuario_sucursal_pk),
    CONSTRAINT usuario_sucursal_uq1 UNIQUE (id_usuario_negocio_fk, id_sucursal_fk),
    CONSTRAINT usuario_sucursal_fk1 FOREIGN KEY (id_negocio_fk)         REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT usuario_sucursal_fk2 FOREIGN KEY (id_usuario_negocio_fk) REFERENCES sis.sis_usuario_negocio (id_usuario_negocio_pk),
    CONSTRAINT usuario_sucursal_fk3 FOREIGN KEY (id_sucursal_fk)        REFERENCES sis.sis_sucursal (id_sucursal_pk),
    CONSTRAINT usuario_sucursal_fk4 FOREIGN KEY (id_estatus_fk)         REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT usuario_sucursal_fk5 FOREIGN KEY (creado_por)            REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT usuario_sucursal_fk6 FOREIGN KEY (actualizado_por)       REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_usuario_sucursal');

-- La cuenta de Firebase de una persona. Tabla global.
CREATE TABLE sis.sis_identidad (
    id_identidad_pk            uuid          NOT NULL,
    id_usuario_fk              uuid          NOT NULL,
    id_proveedor_identidad_fk  smallint      NOT NULL,
    uid_firebase               varchar(128)  NOT NULL,
    correo_cifrado             bytea,
    correo_verificado          boolean       NOT NULL,
    ultimo_acceso_en           timestamptz,
    id_llave_cifrado_fk        uuid,
    id_estatus_fk              smallint      NOT NULL DEFAULT 1,
    version                    integer       NOT NULL,
    creado_por                 uuid          NOT NULL,
    creado_en                  timestamptz   NOT NULL,
    actualizado_por            uuid          NOT NULL,
    actualizado_en             timestamptz   NOT NULL,
    CONSTRAINT identidad_pk  PRIMARY KEY (id_identidad_pk),
    CONSTRAINT identidad_uq1 UNIQUE (uid_firebase),
    CONSTRAINT identidad_fk1 FOREIGN KEY (id_usuario_fk)             REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT identidad_fk2 FOREIGN KEY (id_proveedor_identidad_fk) REFERENCES cat.cat_proveedor_identidad (id_proveedor_identidad_pk),
    CONSTRAINT identidad_fk3 FOREIGN KEY (id_llave_cifrado_fk)       REFERENCES sis.sis_llave_cifrado (id_llave_cifrado_pk),
    CONSTRAINT identidad_fk4 FOREIGN KEY (id_estatus_fk)             REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT identidad_fk5 FOREIGN KEY (creado_por)                REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT identidad_fk6 FOREIGN KEY (actualizado_por)           REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_identidad');

-- Invitación para entrar a un negocio. Del token solo se guarda su hash.
CREATE TABLE sis.sis_invitacion (
    id_invitacion_pk      uuid         NOT NULL,
    id_negocio_fk         uuid         NOT NULL,
    correo_cifrado        bytea        NOT NULL,
    correo_huella         bytea        NOT NULL,
    id_rol_fk             uuid         NOT NULL,
    id_sucursal_fk        uuid,
    hash_token            char(64)     NOT NULL,
    vence_en              timestamptz  NOT NULL,
    aceptada_en           timestamptz,
    id_usuario_acepta_fk  uuid,
    id_llave_cifrado_fk   uuid,
    id_estatus_fk         smallint     NOT NULL DEFAULT 1,
    version               integer      NOT NULL,
    creado_por            uuid         NOT NULL,
    creado_en             timestamptz  NOT NULL,
    actualizado_por       uuid         NOT NULL,
    actualizado_en        timestamptz  NOT NULL,
    CONSTRAINT invitacion_pk  PRIMARY KEY (id_invitacion_pk),
    CONSTRAINT invitacion_uq1 UNIQUE (hash_token),
    CONSTRAINT invitacion_fk1 FOREIGN KEY (id_negocio_fk)        REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT invitacion_fk2 FOREIGN KEY (id_rol_fk)            REFERENCES sis.sis_rol (id_rol_pk),
    CONSTRAINT invitacion_fk3 FOREIGN KEY (id_sucursal_fk)       REFERENCES sis.sis_sucursal (id_sucursal_pk),
    CONSTRAINT invitacion_fk4 FOREIGN KEY (id_usuario_acepta_fk) REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT invitacion_fk5 FOREIGN KEY (id_llave_cifrado_fk)  REFERENCES sis.sis_llave_cifrado (id_llave_cifrado_pk),
    CONSTRAINT invitacion_fk6 FOREIGN KEY (id_estatus_fk)        REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT invitacion_fk7 FOREIGN KEY (creado_por)           REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT invitacion_fk8 FOREIGN KEY (actualizado_por)      REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_invitacion');

-- Dispositivo enrolado por un administrador. Su serie arma los folios de
-- venta. Inactivo significa revocado. De la credencial solo se guarda su hash.
CREATE TABLE sis.sis_dispositivo (
    id_dispositivo_pk     uuid          NOT NULL,
    id_negocio_fk         uuid          NOT NULL,
    id_sucursal_fk        uuid          NOT NULL,
    nombre                varchar(100)  NOT NULL,
    id_plataforma_fk      smallint      NOT NULL,
    serie                 varchar(10)   NOT NULL,
    hash_credencial       char(64)      NOT NULL,
    id_usuario_enrola_fk  uuid          NOT NULL,
    enrolado_en           timestamptz   NOT NULL,
    ultima_conexion_en    timestamptz,
    id_estatus_fk         smallint      NOT NULL DEFAULT 1,
    version               integer       NOT NULL,
    creado_por            uuid          NOT NULL,
    creado_en             timestamptz   NOT NULL,
    actualizado_por       uuid          NOT NULL,
    actualizado_en        timestamptz   NOT NULL,
    CONSTRAINT dispositivo_pk  PRIMARY KEY (id_dispositivo_pk),
    CONSTRAINT dispositivo_uq1 UNIQUE (id_negocio_fk, serie),
    CONSTRAINT dispositivo_fk1 FOREIGN KEY (id_negocio_fk)        REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT dispositivo_fk2 FOREIGN KEY (id_sucursal_fk)       REFERENCES sis.sis_sucursal (id_sucursal_pk),
    CONSTRAINT dispositivo_fk3 FOREIGN KEY (id_plataforma_fk)     REFERENCES cat.cat_plataforma (id_plataforma_pk),
    CONSTRAINT dispositivo_fk4 FOREIGN KEY (id_usuario_enrola_fk) REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT dispositivo_fk5 FOREIGN KEY (id_estatus_fk)        REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT dispositivo_fk6 FOREIGN KEY (creado_por)           REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT dispositivo_fk7 FOREIGN KEY (actualizado_por)      REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_dispositivo', true);

-- Las tablas de 0002 que apuntan a un dispositivo reciben ahora su llave foránea.
ALTER TABLE sis.sis_llave_idempotencia
    ADD CONSTRAINT llave_idempotencia_fk3 FOREIGN KEY (id_dispositivo_fk) REFERENCES sis.sis_dispositivo (id_dispositivo_pk);
ALTER TABLE aud.aud_bitacora
    ADD CONSTRAINT bitacora_fk2 FOREIGN KEY (id_dispositivo_fk) REFERENCES sis.sis_dispositivo (id_dispositivo_pk);

-- Sesión abierta. Inactiva significa cerrada o revocada. Del token de
-- renovación solo se guarda su hash.
CREATE TABLE sis.sis_sesion (
    id_sesion_pk                 uuid         NOT NULL,
    id_negocio_fk                uuid         NOT NULL,
    id_usuario_fk                uuid         NOT NULL,
    id_dispositivo_fk            uuid,
    id_metodo_autenticacion_fk   smallint     NOT NULL,
    hash_token_renovacion        char(64)     NOT NULL,
    vence_en                     timestamptz  NOT NULL,
    ultimo_uso_en                timestamptz  NOT NULL,
    id_estatus_fk                smallint     NOT NULL DEFAULT 1,
    version                      integer      NOT NULL,
    creado_por                   uuid         NOT NULL,
    creado_en                    timestamptz  NOT NULL,
    actualizado_por              uuid         NOT NULL,
    actualizado_en               timestamptz  NOT NULL,
    CONSTRAINT sesion_pk  PRIMARY KEY (id_sesion_pk),
    CONSTRAINT sesion_uq1 UNIQUE (hash_token_renovacion),
    CONSTRAINT sesion_fk1 FOREIGN KEY (id_negocio_fk)              REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT sesion_fk2 FOREIGN KEY (id_usuario_fk)              REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT sesion_fk3 FOREIGN KEY (id_dispositivo_fk)          REFERENCES sis.sis_dispositivo (id_dispositivo_pk),
    CONSTRAINT sesion_fk4 FOREIGN KEY (id_metodo_autenticacion_fk) REFERENCES cat.cat_metodo_autenticacion (id_metodo_autenticacion_pk),
    CONSTRAINT sesion_fk5 FOREIGN KEY (id_estatus_fk)              REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT sesion_fk6 FOREIGN KEY (creado_por)                 REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT sesion_fk7 FOREIGN KEY (actualizado_por)            REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_sesion');

-- PIN de un cajero en un dispositivo. Solo el hash (argon2). El PIN vale
-- únicamente en el dispositivo donde se dio de alta.
CREATE TABLE sis.sis_pin_usuario (
    id_pin_usuario_pk  uuid          NOT NULL,
    id_negocio_fk      uuid          NOT NULL,
    id_usuario_fk      uuid          NOT NULL,
    id_dispositivo_fk  uuid          NOT NULL,
    hash_pin           varchar(200)  NOT NULL,
    intentos_fallidos  integer       NOT NULL,
    bloqueado_hasta    timestamptz,
    id_estatus_fk      smallint      NOT NULL DEFAULT 1,
    version            integer       NOT NULL,
    creado_por         uuid          NOT NULL,
    creado_en          timestamptz   NOT NULL,
    actualizado_por    uuid          NOT NULL,
    actualizado_en     timestamptz   NOT NULL,
    CONSTRAINT pin_usuario_pk  PRIMARY KEY (id_pin_usuario_pk),
    CONSTRAINT pin_usuario_uq1 UNIQUE (id_usuario_fk, id_dispositivo_fk),
    CONSTRAINT pin_usuario_fk1 FOREIGN KEY (id_negocio_fk)     REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT pin_usuario_fk2 FOREIGN KEY (id_usuario_fk)     REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT pin_usuario_fk3 FOREIGN KEY (id_dispositivo_fk) REFERENCES sis.sis_dispositivo (id_dispositivo_pk),
    CONSTRAINT pin_usuario_fk4 FOREIGN KEY (id_estatus_fk)     REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT pin_usuario_fk5 FOREIGN KEY (creado_por)        REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT pin_usuario_fk6 FOREIGN KEY (actualizado_por)   REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_pin_usuario');

-- ---------------------------------------------------------------------------
-- Búsquedas previas a conocer el negocio. Corren con los permisos de su
-- dueño y devuelven lo mínimo: a qué negocio pertenece lo que se presentó.
-- Lo que se presenta es un secreto de alta entropía (o su hash), así que no
-- sirven para recorrer datos de otros negocios.
-- ---------------------------------------------------------------------------

-- Sesión vigente que corresponde al hash de un token de renovación.
CREATE FUNCTION sis.sesion_por_token(p_hash_token char(64))
    RETURNS TABLE (id_sesion uuid, id_negocio uuid, id_usuario uuid)
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, pg_temp
    AS $$
    SELECT sesion.id_sesion_pk, sesion.id_negocio_fk, sesion.id_usuario_fk
    FROM sis.sis_sesion AS sesion
    WHERE sesion.hash_token_renovacion = p_hash_token
      AND sesion.id_estatus_fk = 1
      AND sesion.vence_en > now()
$$;

-- Negocio de un dispositivo activo. Lo usa la entrada con PIN.
CREATE FUNCTION sis.negocio_de_dispositivo(p_id_dispositivo uuid) RETURNS uuid
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, pg_temp
    AS $$
    SELECT dispositivo.id_negocio_fk
    FROM sis.sis_dispositivo AS dispositivo
    WHERE dispositivo.id_dispositivo_pk = p_id_dispositivo
      AND dispositivo.id_estatus_fk = 1
$$;

-- Invitaciones vigentes y sin aceptar para la huella de un correo.
CREATE FUNCTION sis.invitaciones_por_correo(p_correo_huella bytea)
    RETURNS TABLE (id_invitacion uuid, id_negocio uuid)
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, pg_temp
    AS $$
    SELECT invitacion.id_invitacion_pk, invitacion.id_negocio_fk
    FROM sis.sis_invitacion AS invitacion
    WHERE invitacion.correo_huella = p_correo_huella
      AND invitacion.id_estatus_fk = 1
      AND invitacion.aceptada_en IS NULL
      AND invitacion.vence_en > now()
$$;

-- Registra en la bitácora un inicio de sesión (6) o un acceso rechazado (7).
-- El detalle nunca lleva tokens, PIN ni datos de personas.
CREATE FUNCTION aud.registrar_acceso(p_operacion smallint, p_id_registro uuid, p_detalle jsonb)
    RETURNS void
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = pg_catalog, pg_temp
    AS $$
DECLARE
    v_usuario uuid := coalesce(sis.usuario_actual(), '00000000-0000-7000-8000-000000000001'::uuid);
    v_origen  smallint;
BEGIN
    IF p_operacion NOT IN (6, 7) THEN
        RAISE EXCEPTION 'aud.registrar_acceso solo admite inicio de sesión (6) o acceso rechazado (7)';
    END IF;
    SELECT origen.id_origen_operacion_pk INTO STRICT v_origen
    FROM cat.cat_origen_operacion AS origen
    WHERE origen.clave = 'api';

    INSERT INTO aud.aud_bitacora (
        id_bitacora_pk, id_negocio_fk, id_dispositivo_fk, direccion_ip, usuario_bd,
        id_operacion_bitacora_fk, id_origen_operacion_fk, id_momento_bitacora_fk, id_operacion,
        esquema, tabla, id_registro, valores, id_peticion,
        version, creado_por, creado_en, actualizado_por, actualizado_en
    )
    VALUES (
        uuidv7(), sis.negocio_actual(), nullif(current_setting('app.id_dispositivo', true), '')::uuid,
        coalesce(nullif(current_setting('app.direccion_ip', true), '')::inet, inet_client_addr()), session_user,
        p_operacion, v_origen, 2, uuidv7(),
        'sis', 'sis_sesion', p_id_registro::text, aud.sin_secretos(coalesce(p_detalle, '{}'::jsonb)),
        nullif(current_setting('app.id_peticion', true), '')::uuid,
        1, v_usuario, now(), v_usuario, now()
    );
END;
$$;

REVOKE ALL ON FUNCTION sis.sesion_por_token(char), sis.negocio_de_dispositivo(uuid),
    sis.invitaciones_por_correo(bytea), aud.registrar_acceso(smallint, uuid, jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION sis.sesion_por_token(char), sis.negocio_de_dispositivo(uuid),
    sis.invitaciones_por_correo(bytea), aud.registrar_acceso(smallint, uuid, jsonb) TO companion_escritura;
