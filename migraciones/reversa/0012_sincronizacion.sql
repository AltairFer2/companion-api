-- Reversa de 0012: quita la publicación, devuelve el teléfono y el correo al
-- cliente y la credencial al dispositivo, y deja la lectura por columnas, sin
-- las cifradas, como estaba.

-- Las tablas publicadas vuelven a leerse por columnas, sin las sensibles.
DO $$
DECLARE
    v_tabla    record;
    v_columnas text;
BEGIN
    FOR v_tabla IN
        SELECT schemaname AS esquema, tablename AS tabla
          FROM pg_publication_tables WHERE pubname = 'powersync'
    LOOP
        EXECUTE format('REVOKE SELECT ON %I.%I FROM companion_lectura', v_tabla.esquema, v_tabla.tabla);
        SELECT string_agg(quote_ident(column_name), ', ' ORDER BY ordinal_position) INTO v_columnas
          FROM information_schema.columns
         WHERE table_schema = v_tabla.esquema AND table_name = v_tabla.tabla;
        EXECUTE format('GRANT SELECT (%s) ON %I.%I TO companion_lectura',
            v_columnas, v_tabla.esquema, v_tabla.tabla);
    END LOOP;
END;
$$;

DROP PUBLICATION powersync;

-- sis.preparar_tabla vuelve a la forma de 0002.
CREATE OR REPLACE PROCEDURE sis.preparar_tabla(p_esquema text, p_tabla text, p_baja_a_dispositivos boolean DEFAULT false)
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

DROP PROCEDURE sis.publicar_para_dispositivos(text, text);

-- La credencial vuelve al dispositivo. La lectura no la ve: es un hash.
ALTER TABLE sis.sis_dispositivo ADD COLUMN hash_credencial char(64);
UPDATE sis.sis_dispositivo AS dispositivo
   SET hash_credencial = credencial.hash_credencial
  FROM sis.sis_dispositivo_credencial AS credencial
 WHERE credencial.id_dispositivo_fk = dispositivo.id_dispositivo_pk;
ALTER TABLE sis.sis_dispositivo ALTER COLUMN hash_credencial SET NOT NULL;
REVOKE SELECT (hash_credencial) ON sis.sis_dispositivo FROM companion_lectura;
DROP TABLE sis.sis_dispositivo_credencial;

-- El teléfono y el correo vuelven al cliente, todavía cifrados.
ALTER TABLE ope.ope_cliente
    ADD COLUMN telefono_cifrado bytea,
    ADD COLUMN telefono_huella bytea,
    ADD COLUMN correo_cifrado bytea,
    ADD COLUMN correo_huella bytea,
    ADD COLUMN id_llave_cifrado_fk uuid,
    ADD CONSTRAINT cliente_fk2 FOREIGN KEY (id_llave_cifrado_fk) REFERENCES sis.sis_llave_cifrado (id_llave_cifrado_pk);
UPDATE ope.ope_cliente AS cliente
   SET telefono_cifrado = contacto.telefono_cifrado,
       telefono_huella = contacto.telefono_huella,
       correo_cifrado = contacto.correo_cifrado,
       correo_huella = contacto.correo_huella,
       id_llave_cifrado_fk = contacto.id_llave_cifrado_fk
  FROM ope.ope_cliente_contacto AS contacto
 WHERE contacto.id_cliente_fk = cliente.id_cliente_pk;
REVOKE SELECT (telefono_cifrado, telefono_huella, correo_cifrado, correo_huella, id_llave_cifrado_fk)
    ON ope.ope_cliente FROM companion_lectura;
DROP TABLE ope.ope_cliente_contacto;
