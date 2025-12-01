import streamlit as st
import oracledb
import pandas as pd
from datetime import date

# ==========================================
# 0. CONFIGURACIÓN
# ==========================================
st.set_page_config(page_title="Pescanova - Gestión Integral", page_icon="🐟", layout="wide")

USER = "x7771426"  # CAMBIA ESTO POR TU USUARIO
PASSWORD = USER      
HOST = "oracle0.ugr.es"
PORT = 1521
SERVICE_NAME = "practbd"

# Inicializar carrito de ventas en memoria
if 'carrito' not in st.session_state:
    st.session_state.carrito = []

# ==========================================
# 1. FUNCIONES BASE DE DATOS
# ==========================================
def get_connection():
    try:
        dsn = f"{HOST}:{PORT}/{SERVICE_NAME}"
        conn = oracledb.connect(user=USER, password=PASSWORD, dsn=dsn)
        return conn
    except Exception as e:
        st.error(f"❌ Error de conexión: {e}")
        return None

def run_query(conn, query, params=None):
    cursor = conn.cursor()
    try:
        if params: cursor.execute(query, params)
        else: cursor.execute(query)
        
        if cursor.description:
            columns = [col[0] for col in cursor.description]
            data = cursor.fetchall()
            return pd.DataFrame(data, columns=columns)
        return pd.DataFrame()
    except Exception as e:
        st.error(f"⚠️ Error SQL: {e}")
        return pd.DataFrame()
    finally:
        cursor.close()

def run_action(conn, query, params):
    cursor = conn.cursor()
    try:
        cursor.execute(query, params)
        conn.commit()
        return True, "✅ Operación realizada con éxito"
    except Exception as e:
        return False, f"❌ Error: {e}"
    finally:
        cursor.close()

# ==========================================
# 2. UI PRINCIPAL
# ==========================================
conn = get_connection()
if not conn: st.stop()

st.sidebar.image("https://upload.wikimedia.org/wikipedia/commons/thumb/8/82/Pescanova_logo.svg/1200px-Pescanova_logo.svg.png", width=180)
st.sidebar.title("Menú Departamentos")

modulo = st.sidebar.radio(
    "Ir a:",
    ["1. Finanzas (Ingresos/Gastos)",
     "2. Productos (Procesados/Frescos)",
     "3. Ventas y Clientes",
     "4. Logística y Transporte",
     "5. RRHH y Cursos"]
)

st.title(f"🐟 {modulo}")
st.markdown("---")

# =========================================================
# MÓDULO 1: FINANZAS (Corregido: Pide todos los atributos)
# =========================================================
if modulo == "1. Finanzas (Ingresos/Gastos)":
    tab_ing, tab_gas = st.tabs(["💰 Gestión Ingresos", "💸 Gestión Gastos"])

    # --- INGRESOS ---
    with tab_ing:
        st.subheader("Listado de Ingresos")
        st.dataframe(run_query(conn, "SELECT * FROM Ingreso ORDER BY CodIngreso DESC"), use_container_width=True)
        
        st.markdown("### ➕ Registrar Nuevo Ingreso")
        with st.form("form_ingreso"):
            col1, col2 = st.columns(2)
            # Añado Importe y Fecha porque la BD seguro que lo pide
            concepto = col1.text_input("Concepto *", placeholder="Ej: Venta de acciones")
            importe = col2.number_input("Importe (€) *", min_value=0.0, step=10.0)
            fecha = col1.date_input("Fecha Ingreso", value=date.today())
            
            if st.form_submit_button("Guardar Ingreso"):
                # Nota: Asumo que la tabla Ingreso tiene columna Fecha e Importe. 
                # Si tu tabla Ingreso REALMENTE solo tiene Concepto, borra :2 y :3.
                sql = "INSERT INTO Ingreso (Concepto, Importe, Fecha) VALUES (:1, :2, :3)"
                ok, msg = run_action(conn, sql, [concepto, importe, fecha])
                if ok: 
                    st.success(msg)
                    st.rerun()
                else: st.error(msg)

    # --- GASTOS ---
    with tab_gas:
        st.subheader("Listado de Gastos y Responsables")
        sql_gastos = """
            SELECT g.CodGasto, g.Concepto, g.Importe, g.Destinatario, c.DNIEmpleado 
            FROM Gasto g 
            LEFT JOIN Cobra c ON g.CodGasto = c.CodGasto
            ORDER BY g.CodGasto DESC
        """
        st.dataframe(run_query(conn, sql_gastos), use_container_width=True)
        
        st.markdown("### ➕ Registrar Gasto (Requiere Empleado)")
        with st.form("form_gasto"):
            col1, col2 = st.columns(2)
            dni_emp = col1.text_input("DNI Empleado Responsable *").upper()
            destinatario = col2.text_input("Destinatario *")
            concepto_g = col1.text_input("Concepto *")
            importe_g = col2.number_input("Importe (€) *", min_value=0.0)
            
            if st.form_submit_button("Registrar Gasto"):
                # Validar Empleado primero
                res = run_query(conn, "SELECT 1 FROM Empleado WHERE DNIEmpleado=:1", [dni_emp])
                if res.empty:
                    st.error("❌ El empleado no existe. Ve a RRHH y créalo primero.")
                else:
                    try:
                        cursor = conn.cursor()
                        # 1. Insertar Gasto y obtener ID
                        out_id = cursor.var(int)
                        sql = "INSERT INTO Gasto (Destinatario, Concepto, Importe) VALUES (:1, :2, :3) RETURNING CodGasto INTO :4"
                        cursor.execute(sql, [destinatario, concepto_g, importe_g, out_id])
                        id_gasto = out_id.getvalue()[0]
                        
                        # 2. Insertar en Cobra (Relación)
                        cursor.execute("INSERT INTO Cobra (CodGasto, DNIEmpleado) VALUES (:1, :2)", [id_gasto, dni_emp])
                        
                        conn.commit()
                        st.success(f"✅ Gasto {id_gasto} registrado y asignado a {dni_emp}")
                        st.rerun()
                    except Exception as e:
                        conn.rollback()
                        st.error(f"❌ Error en la transacción: {e}")

# =========================================================
# MÓDULO 2: PRODUCTOS (Corregido: Completos)
# =========================================================
elif modulo == "2. Productos (Procesados/Frescos)":
    tipo_prod = st.radio("Selecciona Tipo:", ["Procesados", "Frescos"], horizontal=True)
    
    if tipo_prod == "Procesados":
        st.dataframe(run_query(conn, "SELECT CodProcesado, Nombre, Precio, Peso FROM Procesados ORDER BY CodProcesado"), use_container_width=True)
        
        st.markdown("### ➕ Nuevo Producto Procesado")
        with st.form("add_proc"):
            c1, c2, c3 = st.columns(3)
            nom = c1.text_input("Nombre Producto")
            pre = c2.number_input("Precio (€)", min_value=0.0)
            pes = c3.number_input("Peso (Kg)", min_value=0.0)
            
            if st.form_submit_button("Crear Procesado"):
                try:
                    cur = conn.cursor()
                    out = cur.var(int)
                    cur.execute("INSERT INTO Procesados (Nombre, Precio, Peso) VALUES (:1, :2, :3) RETURNING CodProcesado INTO :4", 
                                [nom, pre, pes, out])
                    conn.commit()
                    st.success(f"✅ Procesado creado con ID: {out.getvalue()[0]}")
                    st.rerun()
                except Exception as e: st.error(f"Error: {e}")

    else: # FRESCOS
        st.dataframe(run_query(conn, "SELECT * FROM ProductosFrescos"), use_container_width=True)
        
        st.markdown("### ➕ Nuevo Producto Fresco")
        st.info("Necesitas saber el ID del producto procesado al que pertenece.")
        with st.form("add_fresco"):
            col1, col2 = st.columns(2)
            fk_id = col1.number_input("ID Procesado (FK) *", min_value=1, step=1)
            lote = col2.text_input("Código de Lote *")
            nom_f = col1.text_input("Nombre Fresco *")
            desc_f = col2.text_input("Descripción *")
            
            if st.form_submit_button("Crear Fresco"):
                # Validar FK
                res = run_query(conn, "SELECT 1 FROM Procesados WHERE CodProcesado=:1", [fk_id])
                if res.empty:
                    st.error("❌ El ID de Procesado no existe.")
                else:
                    ok, msg = run_action(conn, 
                        "INSERT INTO ProductosFrescos (Lote, Nombre, Descripcion, CodProcesado) VALUES (:1, :2, :3, :4)",
                        [lote, nom_f, desc_f, fk_id])
                    if ok: 
                        st.success("✅ Producto fresco insertado.")
                        st.rerun()
                    else: st.error(msg)

# =========================================================
# MÓDULO 3: VENTAS Y CLIENTES (Corregido: Datos cliente completos)
# =========================================================
elif modulo == "3. Ventas y Clientes":
    tab_venta, tab_hist = st.tabs(["🛒 Nueva Venta (TPV)", "📜 Historial"])
    
    with tab_venta:
        c_left, c_right = st.columns([1, 1])
        
        # COLUMNA IZQUIERDA: Añadir productos
        with c_left:
            st.markdown("#### 1. Añadir Productos")
            df_p = run_query(conn, "SELECT CodProcesado, Nombre, Precio FROM Procesados")
            if not df_p.empty:
                prod_sel = st.selectbox("Selecciona Producto", df_p['NOMBRE'].unique())
                cant = st.number_input("Cantidad", 1, 100, 1)
                
                if st.button("⬇️ Añadir al Carrito"):
                    # Buscar datos del seleccionado
                    row = df_p[df_p['NOMBRE'] == prod_sel].iloc[0]
                    st.session_state.carrito.append({
                        "id": int(row['CODPROCESADO']),
                        "nombre": row['NOMBRE'],
                        "precio": float(row['PRECIO']),
                        "cantidad": cant,
                        "subtotal": float(row['PRECIO']) * cant
                    })
                    st.success("Añadido")
            else:
                st.warning("No hay productos procesados en la base de datos.")

            # Mostrar Carrito
            st.markdown("#### 2. Carrito")
            if st.session_state.carrito:
                df_c = pd.DataFrame(st.session_state.carrito)
                st.dataframe(df_c, use_container_width=True)
                st.markdown(f"**TOTAL ESTIMADO: {df_c['subtotal'].sum():.2f} €**")
                if st.button("Vaciar Carrito"):
                    st.session_state.carrito = []
                    st.rerun()
            else:
                st.info("El carrito está vacío.")

        # COLUMNA DERECHA: Datos Cliente y Confirmar
        with c_right:
            st.markdown("#### 3. Datos del Cliente y Confirmación")
            with st.form("form_venta_fin"):
                dni_c = st.text_input("DNI Cliente *").upper()
                st.markdown("*Si el cliente es nuevo, rellena los siguientes campos:*")
                nom_c = st.text_input("Nombre")
                tel_c = st.text_input("Teléfono")
                dir_c = st.text_input("Dirección")
                
                estado = st.selectbox("Estado Venta", ["Pendiente", "Pagada"])
                
                if st.form_submit_button("✅ Finalizar Venta"):
                    if not st.session_state.carrito:
                        st.error("Carrito vacío.")
                    elif not dni_c:
                        st.error("El DNI es obligatorio.")
                    else:
                        try:
                            cur = conn.cursor()
                            # 1. Chequear / Crear Cliente
                            cur.execute("SELECT 1 FROM Cliente WHERE DNI=:1", [dni_c])
                            if not cur.fetchone():
                                if not nom_c or not tel_c or not dir_c:
                                    st.error("❌ Cliente nuevo: Nombre, Teléfono y Dirección son obligatorios.")
                                    st.stop()
                                cur.execute("INSERT INTO Cliente (DNI, Nombre, Telefono, Direccion) VALUES (:1, :2, :3, :4)",
                                           [dni_c, nom_c, tel_c, dir_c])
                                st.info("ℹ️ Cliente nuevo registrado.")
                            
                            # 2. Crear Venta
                            out_v = cur.var(int)
                            cur.execute("INSERT INTO Venta (Fecha, DNICliente, Estado_venta) VALUES (SYSDATE, :1, :2) RETURNING CodVenta INTO :3",
                                       [dni_c, estado, out_v])
                            id_venta = out_v.getvalue()[0]
                            
                            # 3. Insertar Detalles
                            for item in st.session_state.carrito:
                                cur.execute("INSERT INTO DetalleVenta (CodVenta, CodProcesado, Cantidad) VALUES (:1, :2, :3)",
                                           [id_venta, item['id'], item['cantidad']])
                            
                            conn.commit()
                            st.success(f"🎉 Venta {id_venta} realizada con éxito!")
                            st.session_state.carrito = []
                            st.rerun()
                        except Exception as e:
                            conn.rollback()
                            st.error(f"Error: {e}")

    with tab_hist:
        sql_hist = """
            SELECT v.CodVenta, v.Fecha, c.Nombre as Cliente, v.Estado_venta
            FROM Venta v JOIN Cliente c ON v.DNICliente = c.DNI ORDER BY v.CodVenta DESC
        """
        st.dataframe(run_query(conn, sql_hist), use_container_width=True)

# =========================================================
# MÓDULO 4: LOGÍSTICA (Corregido: Pide Licencia)
# =========================================================
elif modulo == "4. Logística y Transporte":
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.subheader("Flota de Camiones")
        st.dataframe(run_query(conn, "SELECT Matricula, Marca, Modelo, Tipo, Capacidad FROM Flota"), use_container_width=True)
        
        st.subheader("Transportistas Activos")
        st.dataframe(run_query(conn, "SELECT t.DNITransportista, e.Nombre, t.Licencia_Conduccion FROM Transportista t JOIN Empleado e ON t.DNITransportista = e.DNIEmpleado"), use_container_width=True)

    with col2:
        st.markdown("### 👮 Alta Transportista")
        with st.form("form_trans"):
            dni_t = st.text_input("DNI Empleado *").upper()
            licencia = st.text_input("Licencia Conducción *")
            matricula = st.text_input("Matrícula Camión *")
            
            if st.form_submit_button("Asignar"):
                # Validaciones previas
                if not run_query(conn, "SELECT 1 FROM Empleado WHERE DNIEmpleado=:1", [dni_t]).empty:
                    # Validar si ya es transportista
                    if not run_query(conn, "SELECT 1 FROM Transportista WHERE DNITransportista=:1", [dni_t]).empty:
                         st.warning("Este empleado ya es transportista. Solo asignaremos el camión.")
                         sql_t = None
                    else:
                         sql_t = "INSERT INTO Transportista (DNITransportista, Licencia_Conduccion) VALUES (:1, :2)"
                    
                    try:
                        cur = conn.cursor()
                        if sql_t:
                            cur.execute(sql_t, [dni_t, licencia])
                        
                        cur.execute("INSERT INTO Conduce (DNITransportista, Matricula) VALUES (:1, :2)", [dni_t, matricula])
                        conn.commit()
                        st.success("✅ Operación completada.")
                        st.rerun()
                    except Exception as e:
                        conn.rollback()
                        st.error(f"Error: {e}")
                else:
                    st.error("El empleado no existe.")

# =========================================================
# MÓDULO 5: RRHH Y CURSOS
# =========================================================
elif modulo == "5. RRHH y Cursos":
    tab_emp, tab_cur, tab_mat = st.tabs(["👥 Empleados", "🎓 Cursos", "📝 Matriculación"])
    
    with tab_emp:
        st.dataframe(run_query(conn, "SELECT * FROM Empleado"), use_container_width=True)
        st.markdown("#### Nuevo Empleado")
        with st.form("new_emp"):
            c1, c2 = st.columns(2)
            dni = c1.text_input("DNI (con letra) *").upper()
            nom = c2.text_input("Nombre *")
            tel = c1.text_input("Teléfono")
            edad = c2.number_input("Edad", 18, 100, 30)
            if st.form_submit_button("Guardar Empleado"):
                ok, msg = run_action(conn, "INSERT INTO Empleado (DNIEmpleado, Nombre, Telefono, Edad) VALUES (:1, :2, :3, :4)",
                                    [dni, nom, tel, edad])
                if ok: st.success("Guardado"); st.rerun()
                else: st.error(msg)

    with tab_cur:
        st.dataframe(run_query(conn, "SELECT * FROM Cursos ORDER BY F_inicio DESC"), use_container_width=True)
        st.markdown("#### Crear Curso")
        with st.form("new_curso"):
            col1, col2 = st.columns(2)
            fi = col1.date_input("Inicio")
            ff = col2.date_input("Fin")
            coste = st.number_input("Coste Curso", 0.0)
            if st.form_submit_button("Crear"):
                ok, msg = run_action(conn, "INSERT INTO Cursos (F_inicio, F_fin, Coste) VALUES (:1, :2, :3)", [fi, ff, coste])
                if ok: st.success("Curso creado"); st.rerun()
                else: st.error(msg)
    
    with tab_mat:
        st.markdown("#### Asignar Empleado a Curso")
        with st.form("matr_form"):
            col1, col2 = st.columns(2)
            id_c = col1.number_input("ID Curso", min_value=1)
            dni_m = col2.text_input("DNI Empleado").upper()
            if st.form_submit_button("Matricular"):
                ok, msg = run_action(conn, "INSERT INTO Cursa (CodCurso, DNIEmpleado) VALUES (:1, :2)", [id_c, dni_m])
                if ok: st.success("Matriculado correctamente"); st.rerun()
                else: st.error(msg)

conn.close()