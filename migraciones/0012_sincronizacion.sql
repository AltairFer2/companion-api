-- 0012: la base queda lista para que PowerSync la replique.
--
-- PowerSync copia cada tabla publicada completa (SELECT *), así que una tabla
-- que baja a los dispositivos no puede guardar nada sensible: el usuario de
-- replicación no debe leerlo. Por eso lo cifrado y lo secreto pasan a tablas
-- aparte que nunca bajan:
--   * el teléfono y el correo del cliente, a ope_cliente_contacto;
--   * la credencial del dispositivo, a sis_dispositivo_credencial.
-- Después, el usuario de solo lectura puede leer completas las tablas que bajan,
-- y la publicación powersync dice cuáles replica. Qué recibe cada dispositivo
-- lo deciden las reglas de sincronización de powersync/.

-- --- Teléfono y correo del cliente ---------------------------------------------
-- Un registro por cliente. Lo cifrado sigue atado al cliente (tabla ope_cliente y
-- su llave), no a esta fila: así lo que ya estaba cifrado se mueve sin volver a
-- cifrarse y copiarlo a otro cliente se sigue detectando al descifrar.
CREATE TABLE ope.ope_cliente_contacto (
    id_cliente_contacto_pk  uuid          NOT NULL,
    id_negocio_fk           uuid          NOT NULL,
    id_cliente_fk           uuid          NOT NULL,
    telefono_cifrado        bytea,
    telefono_huella         bytea,
    correo_cifrado          bytea,
    correo_huella           bytea,
    id_llave_cifrado_fk     uuid,
    id_estatus_fk           smallint      NOT NULL DEFAULT 1,
    version                 integer       NOT NULL,
    creado_por              uuid          NOT NULL,
    creado_en               timestamptz   NOT NULL,
    actualizado_por         uuid          NOT NULL,
    actualizado_en          timestamptz   NOT NULL,
    CONSTRAINT cliente_contacto_pk  PRIMARY KEY (id_cliente_contacto_pk),
    CONSTRAINT cliente_contacto_uq1 UNIQUE (id_cliente_fk),
    CONSTRAINT cliente_contacto_fk1 FOREIGN KEY (id_negocio_fk)       REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT cliente_contacto_fk2 FOREIGN KEY (id_cliente_fk)       REFERENCES ope.ope_cliente (id_cliente_pk),
    CONSTRAINT cliente_contacto_fk3 FOREIGN KEY (id_llave_cifrado_fk) REFERENCES sis.sis_llave_cifrado (id_llave_cifrado_pk),
    CONSTRAINT cliente_contacto_fk4 FOREIGN KEY (id_estatus_fk)       REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT cliente_contacto_fk5 FOREIGN KEY (creado_por)          REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT cliente_contacto_fk6 FOREIGN KEY (actualizado_por)     REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_cliente_contacto');

-- La fila de contacto toma el identificador de su cliente: es la misma persona.
INSERT INTO ope.ope_cliente_contacto (
    id_cliente_contacto_pk, id_negocio_fk, id_cliente_fk, telefono_cifrado, telefono_huella,
    correo_cifrado, correo_huella, id_llave_cifrado_fk)
SELECT id_cliente_pk, id_negocio_fk, id_cliente_pk, telefono_cifrado, telefono_huella,
       correo_cifrado, correo_huella, id_llave_cifrado_fk
  FROM ope.ope_cliente
 WHERE telefono_cifrado IS NOT NULL OR correo_cifrado IS NOT NULL;

ALTER TABLE ope.ope_cliente
    DROP CONSTRAINT cliente_fk2,
    DROP COLUMN telefono_cifrado,
    DROP COLUMN telefono_huella,
    DROP COLUMN correo_cifrado,
    DROP COLUMN correo_huella,
    DROP COLUMN id_llave_cifrado_fk;

-- --- Credencial del dispositivo ------------------------------------------------
-- Solo su hash, como antes. Un registro por dispositivo.
CREATE TABLE sis.sis_dispositivo_credencial (
    id_dispositivo_credencial_pk  uuid          NOT NULL,
    id_negocio_fk                 uuid          NOT NULL,
    id_dispositivo_fk             uuid          NOT NULL,
    hash_credencial               char(64)      NOT NULL,
    id_estatus_fk                 smallint      NOT NULL DEFAULT 1,
    version                       integer       NOT NULL,
    creado_por                    uuid          NOT NULL,
    creado_en                     timestamptz   NOT NULL,
    actualizado_por               uuid          NOT NULL,
    actualizado_en                timestamptz   NOT NULL,
    CONSTRAINT dispositivo_credencial_pk  PRIMARY KEY (id_dispositivo_credencial_pk),
    CONSTRAINT dispositivo_credencial_uq1 UNIQUE (id_dispositivo_fk),
    CONSTRAINT dispositivo_credencial_fk1 FOREIGN KEY (id_negocio_fk)     REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT dispositivo_credencial_fk2 FOREIGN KEY (id_dispositivo_fk) REFERENCES sis.sis_dispositivo (id_dispositivo_pk),
    CONSTRAINT dispositivo_credencial_fk3 FOREIGN KEY (id_estatus_fk)     REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT dispositivo_credencial_fk4 FOREIGN KEY (creado_por)        REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT dispositivo_credencial_fk5 FOREIGN KEY (actualizado_por)   REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_dispositivo_credencial');

INSERT INTO sis.sis_dispositivo_credencial (
    id_dispositivo_credencial_pk, id_negocio_fk, id_dispositivo_fk, hash_credencial)
SELECT id_dispositivo_pk, id_negocio_fk, id_dispositivo_pk, hash_credencial
  FROM sis.sis_dispositivo;

ALTER TABLE sis.sis_dispositivo DROP COLUMN hash_credencial;

-- --- Una tabla que baja a los dispositivos ----------------------------------------
-- A partir de aquí, sis.preparar_tabla(..., true) rechaza una tabla con datos
-- sensibles, le da al usuario de solo lectura la tabla completa (también las
-- columnas que se le agreguen después) y la agrega a la publicación.
CREATE PUBLICATION powersync;

CREATE PROCEDURE sis.publicar_para_dispositivos(p_esquema text, p_tabla text)
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_sensibles text;
BEGIN
    SELECT string_agg(column_name, ', ' ORDER BY ordinal_position) INTO v_sensibles
    FROM information_schema.columns
    WHERE table_schema = p_esquema AND table_name = p_tabla
      AND (column_name LIKE '%\_cifrado' OR column_name LIKE '%\_huella'
           OR column_name LIKE 'hash\_%'
           OR column_name IN ('id_llave_cifrado_fk', 'llave_envuelta'));
    IF v_sensibles IS NOT NULL THEN
        RAISE EXCEPTION 'La tabla %.% baja a los dispositivos y guarda datos sensibles (%): van en una tabla aparte.',
            p_esquema, p_tabla, v_sensibles;
    END IF;
    EXECUTE format('GRANT SELECT ON %I.%I TO companion_lectura', p_esquema, p_tabla);
    EXECUTE format('ALTER PUBLICATION powersync ADD TABLE %I.%I', p_esquema, p_tabla);
END;
$$;

CREATE OR REPLACE PROCEDURE sis.preparar_tabla(p_esquema text, p_tabla text, p_baja_a_dispositivos boolean DEFAULT false)
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_corta       text := substr(p_tabla, 5);
    v_con_negocio boolean;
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
        CALL sis.publicar_para_dispositivos(p_esquema, p_tabla);
    END IF;
END;
$$;

-- Las tablas que ya bajaban: las que el usuario de solo lectura podía leer.
-- sis_usuario no entra: guarda el correo cifrado y conserva su lectura parcial
-- hasta que su correo se separe, cuando los usuarios se sincronicen.
DO $$
DECLARE
    v_tabla record;
BEGIN
    FOR v_tabla IN
        SELECT DISTINCT table_schema AS esquema, table_name AS tabla
          FROM information_schema.column_privileges
         WHERE grantee = 'companion_lectura'
           AND NOT (table_schema = 'sis' AND table_name = 'sis_usuario')
         ORDER BY 1, 2
    LOOP
        CALL sis.publicar_para_dispositivos(v_tabla.esquema, v_tabla.tabla);
    END LOOP;
END;
$$;
