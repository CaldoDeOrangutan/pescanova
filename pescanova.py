# -*- coding: utf-8 -*-
"""
Sistema Unificado de Gestión - Pescanova
Integra: Ingresos/Gastos, Productos, Ventas/Clientes, Viajes/Transportes y RRHH/Cursos
"""

import oracledb
import sys
import signal
from datetime import date

# ========= CONFIGURACIÓN =========
# IMPORTANTE: Ajusta estos valores según tu usuario
USER = "x7771426"  # Cambiar por tu usuario
PASSWORD = USER      # Cambiar si es diferente
HOST = "oracle0.ugr.es"
PORT = 1521
SERVICE_NAME = "practbd"
CURRENT_SCHEMA = None  # Si trabajas con otro schema, ponlo aquí

# ========= UTILIDADES GENERALES =========
_NIF_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"

def nif_letra(dni8: str) -> str:
    """Calcula la letra del NIF a partir de 8 dígitos"""
    if not dni8.isdigit() or len(dni8) != 8:
        raise ValueError("DNI numérico inválido")
    return _NIF_LETTERS[int(dni8) % 23]

def nif_valido(nif: str) -> bool:
    """Valida un NIF completo (8 dígitos + letra)"""
    nif = nif.strip().upper()
    return len(nif) == 9 and nif[:-1].isdigit() and nif[-1].isalpha() and nif_letra(nif[:-1]) == nif[-1]

class GracefulKiller:
    """Manejo de Ctrl+C para cancelar operaciones"""
    def __init__(self):
        self.interrupted = False
        self.original_handler = signal.signal(signal.SIGINT, self.handler)

    def handler(self, signum, frame):
        if self.interrupted:
            print("\n[!] Segunda interrupción. Saliendo...")
            sys.exit(1)
        self.interrupted = True
        print("\n[!] Ctrl+C detectado. Cancelando operación en curso...")
        raise KeyboardInterrupt
    
    def restore(self):
        signal.signal(signal.SIGINT, self.original_handler)

def pedir(texto, tipo=str, obligatorio=True):
    """Solicita entrada al usuario con validación"""
    while True:
        val = input(texto).strip()
        if not val and obligatorio:
            print("  -> Campo obligatorio.")
            continue
        if not val and not obligatorio:
            return None
        try:
            return tipo(val)
        except ValueError:
            print(f"  -> Valor incorrecto.")

def pedir_nuevo(etiqueta, valor_actual, transform=lambda x: x):
    """Para modificar: muestra valor actual y permite mantenerlo con Enter"""
    print(f"  - {etiqueta} actual: {valor_actual}")
    val = input(f"    Nuevo valor [Enter mantiene]: ").strip()
    if not val:
        return valor_actual
    try:
        return transform(val)
    except Exception:
        print(f"    -> Valor inválido. Se mantiene el anterior.")
        return valor_actual

def pedir_dni():
    """Solicita un DNI válido"""
    while True:
        dni = input("DNI (8 dígitos + letra): ").strip().upper()
        if not nif_valido(dni):
            print("  -> DNI/NIF inválido (8 dígitos + letra correcta). Intenta de nuevo.")
            continue
        return dni

# ========= CONEXIÓN =========
def get_conn():
    """Establece conexión con Oracle"""
    dsn = f"{HOST}:{PORT}/{SERVICE_NAME}"
    try:
        cn = oracledb.connect(user=USER, password=PASSWORD, dsn=dsn)
        cn.autocommit = False
        if CURRENT_SCHEMA:
            with cn.cursor() as c:
                c.execute(f"ALTER SESSION SET CURRENT_SCHEMA = {CURRENT_SCHEMA}")
        return cn
    except oracledb.Error as e:
        print(f"Error crítico conectando a Oracle: {e}")
        print("Consejo: Verifica que estás conectado a la VPN de la UGR.")
        sys.exit(1)

# ========================================================================
# MÓDULO 1: INGRESOS Y GASTOS
# ========================================================================

def listar_ingresos(cn):
    """Lista todos los ingresos"""
    sql = "SELECT CodIngreso, Concepto FROM Ingreso ORDER BY CodIngreso"
    print("\n=== LISTADO DE INGRESOS ===")
    with cn.cursor() as c:
        for row in c.execute(sql):
            print(f"ID: {row[0]} | Concepto: {row[1]}")

def listar_gastos(cn):
    """Muestra gastos y quién los cobra"""
    sql = """
    SELECT g.CodGasto, g.Destinatario, g.Importe, g.Concepto, c.DNIEmpleado, e.Nombre
    FROM Gasto g
    LEFT JOIN Cobra c ON g.CodGasto = c.CodGasto
    LEFT JOIN Empleado e ON c.DNIEmpleado = e.DNIEmpleado
    ORDER BY g.CodGasto
    """
    print("\n=== LISTADO DE GASTOS ===")
    print(f"{'ID':<5} | {'Destinatario':<15} | {'Importe':<9} | {'Empleado (DNI)':<15} | {'Concepto'}")
    print("-" * 80)
    with cn.cursor() as c:
        for row in c.execute(sql):
            importe_val = float(row[2]) if row[2] is not None else 0.0
            importe = f"{importe_val:.2f}€"
            dni_emp = row[4] if row[4] else "SIN ASIGNAR"
            print(f"{row[0]:<5} | {row[1]:<15} | {importe:<9} | {dni_emp:<15} | {row[3]}")

def borrar_ingreso_demo_rollback(cn):
    """Demuestra el uso de ROLLBACK estándar"""
    listar_ingresos(cn)
    try:
        id_ing = int(input("\nID Ingreso a borrar (0 para salir): "))
        if id_ing == 0: return
    except ValueError: return

    cur = cn.cursor()
    try:
        cur.execute("SELECT Concepto FROM Ingreso WHERE CodIngreso=:1", [id_ing])
        row = cur.fetchone()
        if not row:
            print("Error: No existe ese ingreso.")
            return

        cur.execute("DELETE FROM Ingreso WHERE CodIngreso=:1", [id_ing])
        
        print(f"\nATENCION! El ingreso '{row[0]}' ha sido eliminado de la memoria temporal.")
        
        confirmacion = input("¿Confirmar borrado definitivamente? (s/n): ").lower()

        if confirmacion == 's':
            cn.commit()
            print("COMMIT ejecutado. El dato ha desaparecido para siempre.")
        else:
            cn.rollback()
            print("ROLLBACK ejecutado. La operación de borrado se ha cancelado.")

    except Exception as e:
        cn.rollback()
        print(f"Error técnico: {e}")
    finally:
        cur.close()

def borrar_gasto(cn):
    """Borra un gasto y su referencia en la tabla Cobra"""
    listar_gastos(cn)
    try:
        id_gasto = int(input("\nID Gasto a borrar (0 para salir): "))
        if id_gasto == 0: return
    except ValueError: return

    cur = cn.cursor()
    try:
        cur.execute("SELECT Destinatario, Importe FROM Gasto WHERE CodGasto=:1", [id_gasto])
        row = cur.fetchone()
        if not row:
            print("Error: No existe ese gasto.")
            return
        
        confirmacion = input("¿Confirmar borrado definitivamente? (s/n): ").lower()

        if confirmacion == 's':
            cur.execute("DELETE FROM Cobra WHERE CodGasto=:1", [id_gasto])
            cur.execute("DELETE FROM Gasto WHERE CodGasto=:1", [id_gasto])
            cn.commit()
            print("COMMIT ejecutado. Gasto eliminado correctamente.")
        else:
            cn.rollback()
            print("Operación cancelada.")

    except Exception as e:
        cn.rollback()
        print(f"Error técnico al borrar gasto: {e}")
    finally:
        cur.close()

def empleado_existe(cn, dni):
    """Verifica si existe un empleado"""
    with cn.cursor() as c:
        c.execute("SELECT 1 FROM Empleado WHERE DNIEmpleado = :1", [dni])
        return c.fetchone() is not None

def crear_empleado(cn, dni):
    """Crea un empleado básico"""
    nombre = input("   Nombre nuevo empleado: ")
    with cn.cursor() as c:
        c.execute("INSERT INTO Empleado (DNIEmpleado, Nombre, Telefono, Edad) VALUES (:1, :2, '000000000', 30)",
                  [dni, nombre])

def registrar_gasto_con_savepoint(cn):
    """Implementa SAVEPOINT y ROLLBACK TO"""
    print("Objetivo: Crear un empleado nuevo y asignarle un gasto.")
    print("          Si el gasto falla, NO queremos borrar al empleado creado.")
    
    dni = input("DNI Empleado (ID): ").strip().upper()
    
    cur = cn.cursor()
    
    try:
        empleado_nuevo = False
        if not empleado_existe(cn, dni):
            crear_empleado(cn, dni)
            empleado_nuevo = True
            print(f"   [1/4] Empleado {dni} insertado en memoria.")
        else:
            print(f"   [1/4] El empleado ya existía.")

        cur.execute("SAVEPOINT punto_seguro_empleado") 
        print("   [2/4] SAVEPOINT 'punto_seguro_empleado' creado.")

        print("\n   --- Ahora vamos a insertar el gasto ---")
        
        destinatario = input("   Destinatario: ")
        concepto = input("   Concepto gasto: ")
        importe_str = input("   Importe: ")

        importe = float(importe_str) 

        out_id = cur.var(int)
        cur.execute("""INSERT INTO Gasto (Destinatario, Concepto, Importe) 
                       VALUES (:1, :2, :3) RETURNING CodGasto INTO :4""",
                    [destinatario, concepto, importe, out_id])
        
        valores_devueltos = out_id.getvalue()
        if valores_devueltos:
            cod_gasto = int(valores_devueltos[0])
        else:
            raise Exception("No se generó ningún ID de gasto.")
        
        cur.execute("INSERT INTO Cobra (CodGasto, DNIEmpleado) VALUES (:1, :2)", 
                    [cod_gasto, dni])
        
        print(f"   [3/4] Gasto insertado correctamente ID: {cod_gasto}")

        cn.commit()
        print("   [4/4] TODO CORRECTO. Commit realizado.")

    except ValueError:
        print("\n   ERROR DETECTADO! Has introducido un importe inválido.")
        if empleado_nuevo:
            print("   Activando protocolo de recuperación...")
            cur.execute("ROLLBACK TO SAVEPOINT punto_seguro_empleado")
            cn.commit()
            print(f"   RECUPERACION COMPLETADA: El Gasto se canceló,")
            print(f"      PERO el Empleado {dni} se ha guardado correctamente.")
        else:
            cn.rollback()
            print("   Operación cancelada completamente.")
        
    except oracledb.Error as e:
        print(f"\n   ERROR DE ORACLE: {e}")
        if empleado_nuevo:
            cur.execute("ROLLBACK TO SAVEPOINT punto_seguro_empleado")
            cn.commit()
            print(f"   El Empleado {dni} se ha guardado.")
        else:
            cn.rollback()
        
    finally:
        cur.close()

def menu_ingresos_gastos(cn):
    """Menú del módulo de Ingresos y Gastos"""
    while True:
        print("\n" + "="*50)
        print("MÓDULO: INGRESOS Y GASTOS")
        print("="*50)
        print("1. Ver Ingresos")
        print("2. Ver Gastos")
        print("3. Borrar Ingreso (Demo ROLLBACK)")
        print("4. Borrar Gasto")
        print("5. Registrar Gasto con Empleado (Demo SAVEPOINT)")
        print("0. Volver al menú principal")
        print("="*50)
        
        op = input("Elige opción: ")
        
        if op == "1": listar_ingresos(cn)
        elif op == "2": listar_gastos(cn)
        elif op == "3": borrar_ingreso_demo_rollback(cn)
        elif op == "4": borrar_gasto(cn)
        elif op == "5": registrar_gasto_con_savepoint(cn)
        elif op == "0": break

# ========================================================================
# MÓDULO 2: PRODUCTOS PROCESADOS Y FRESCOS
# ========================================================================

def listar_productos_procesados(cn):
    """Devuelve lista de diccionarios de todos los procesados"""
    sql = "SELECT CodProcesado, Nombre, Precio, Peso FROM Procesados ORDER BY CodProcesado"
    res = []
    with cn.cursor() as c:
        for row in c.execute(sql):
            res.append({
                "cod_procesado": int(row[0]),
                "nombre": row[1] or "Sin nombre",
                "precio": float(row[2]) if row[2] is not None else 0.0,
                "peso": float(row[3]) if row[3] is not None else 0.0
            })
    return res

def procesado_existe(cn, cod_proc):
    """Verifica si existe un producto procesado"""
    with cn.cursor() as c:
        c.execute("SELECT 1 FROM Procesados WHERE CodProcesado = :1", [cod_proc])
        return c.fetchone() is not None

def get_procesado(cn, cod_proc):
    """Obtiene datos de un procesado"""
    sql = "SELECT Nombre, Precio, Peso FROM Procesados WHERE CodProcesado = :1"
    with cn.cursor() as c:
        c.execute(sql, [cod_proc])
        row = c.fetchone()
        if row:
            return {"nombre": row[0], "precio": row[1], "peso": row[2]}
        return None

def crear_procesado(cn, nombre, precio, peso):
    """Crea un producto procesado"""
    cur = cn.cursor()
    cur.execute("SAVEPOINT crear_procesado_sp")
    try:
        out_cod = cur.var(int)
        cur.execute(
            "INSERT INTO Procesados (Nombre, Precio, Peso) VALUES (:1, :2, :3) RETURNING CodProcesado INTO :4",
            [nombre, precio, peso, out_cod]
        )
        return int(out_cod.getvalue())
    except Exception:
        cur.execute("ROLLBACK TO crear_procesado_sp")
        cur.execute(
            "INSERT INTO Procesados (Nombre, Precio, Peso) VALUES (:1, :2, :3)",
            [nombre, precio, peso]
        )
        cur.execute("SELECT MAX(CodProcesado) FROM Procesados")
        return int(cur.fetchone()[0])
    finally:
        cur.close()

def update_procesado(cn, cod_proc, nombre, precio, peso):
    """Actualiza un producto procesado"""
    sql = "UPDATE Procesados SET Nombre = :1, Precio = :2, Peso = :3 WHERE CodProcesado = :4"
    with cn.cursor() as c:
        c.execute(sql, [nombre, precio, peso, cod_proc])

def listar_productos_frescos(cn):
    """Devuelve lista de productos frescos"""
    sql = """
        SELECT pf.CodProd, pf.Lote, pf.Nombre, pf.CodProcesado 
        FROM ProductosFrescos pf
        ORDER BY pf.CodProd
    """
    res = []
    with cn.cursor() as c:
        for row in c.execute(sql):
            res.append({
                "cod_prod": int(row[0]),
                "lote": row[1],
                "nombre": row[2],
                "fk_procesado": int(row[3])
            })
    return res

def producto_fresco_existe(cn, cod_prod):
    """Verifica si existe un producto fresco"""
    with cn.cursor() as c:
        c.execute("SELECT 1 FROM ProductosFrescos WHERE CodProd = :1", [cod_prod])
        return c.fetchone() is not None

def get_fresco(cn, cod_prod):
    """Obtiene datos de un producto fresco"""
    sql = "SELECT Lote, Nombre, Descripcion, CodProcesado FROM ProductosFrescos WHERE CodProd = :1"
    with cn.cursor() as c:
        c.execute(sql, [cod_prod])
        row = c.fetchone()
        if row:
            return {"lote": row[0], "nombre": row[1], "descripcion": row[2], "cod_procesado": row[3]}
        return None

def crear_producto_fresco(cn, lote, nombre, descripcion, cod_procesado):
    """Crea un producto fresco"""
    cur = cn.cursor()
    cur.execute("SAVEPOINT crear_fresco_sp")
    try:
        out_cod = cur.var(int)
        cur.execute(
            "INSERT INTO ProductosFrescos (Lote, Nombre, Descripcion, CodProcesado) "
            "VALUES (:1, :2, :3, :4) RETURNING CodProd INTO :5",
            [lote, nombre, descripcion, cod_procesado, out_cod]
        )
        return int(out_cod.getvalue())
    except Exception:
        cur.execute("ROLLBACK TO crear_fresco_sp")
        cur.execute(
            "INSERT INTO ProductosFrescos (Lote, Nombre, Descripcion, CodProcesado) "
            "VALUES (:1, :2, :3, :4)",
            [lote, nombre, descripcion, cod_procesado]
        )
        cur.execute("SELECT MAX(CodProd) FROM ProductosFrescos")
        return int(cur.fetchone()[0])
    finally:
        cur.close()

def update_fresco(cn, cod_prod, lote, nombre, descripcion, cod_procesado):
    """Actualiza un producto fresco"""
    sql = """
        UPDATE ProductosFrescos 
        SET Lote = :1, Nombre = :2, Descripcion = :3, CodProcesado = :4 
        WHERE CodProd = :5
    """
    with cn.cursor() as c:
        c.execute(sql, [lote, nombre, descripcion, cod_procesado, cod_prod])

def mostrar_catalogo_procesados(lista):
    """Muestra catálogo de procesados"""
    print("\n--- LISTADO PROCESADOS ---")
    print(f"{'COD':<5} | {'NOMBRE':<30} | {'PRECIO':<8} | {'PESO':<6}")
    print("-" * 60)
    for p in lista:
        print(f"{p['cod_procesado']:<5} | {p['nombre']:<30} | {p['precio']:<8.2f} | {p['peso']:<6.2f}")
    print("-" * 60)

def mostrar_catalogo_frescos(lista):
    """Muestra catálogo de frescos"""
    print("\n--- LISTADO FRESCOS ---")
    print(f"{'COD':<5} | {'LOTE':<10} | {'NOMBRE':<30} | {'FK_PROC':<8}")
    print("-" * 65)
    for p in lista:
        print(f"{p['cod_prod']:<5} | {p['lote']:<10} | {p['nombre']:<30} | {p['fk_procesado']:<8}")
    print("-" * 65)

def menu_crear_procesado(cn):
    """Menú para crear procesado"""
    print("\n=== ALTA NUEVO PROCESADO ===")
    nombre = pedir("Nombre: ")
    precio = pedir("Precio: ", tipo=float)
    peso = pedir("Peso (kg): ", tipo=float)

    new_id = crear_procesado(cn, nombre, precio, peso)
    print(f"✅ Procesado creado (ID: {new_id}). Se guardará al confirmar.")

def menu_modificar_procesado(cn):
    """Menú para modificar procesado"""
    lista = listar_productos_procesados(cn)
    if not lista:
        print("No hay productos para modificar.")
        return
    mostrar_catalogo_procesados(lista)

    cod = pedir("Introduce ID Procesado a editar: ", tipo=int)

    datos = get_procesado(cn, cod)
    if not datos:
        print("❌ Ese código no existe.")
        return

    print(f"\nEditando Procesado {cod}:")
    nom = pedir_nuevo("Nombre", datos['nombre'])
    pre = pedir_nuevo("Precio", datos['precio'], transform=float)
    pes = pedir_nuevo("Peso", datos['peso'], transform=float)

    update_procesado(cn, cod, nom, pre, pes)
    print("✅ Procesado actualizado. Se guardará al confirmar.")

def menu_crear_fresco(cn):
    """Menú para crear fresco"""
    print("\n=== ALTA NUEVO FRESCO ===")
    
    print("--- Selecciona el Procesado al que pertenece ---")
    mostrar_catalogo_procesados(listar_productos_procesados(cn))
    
    while True:
        fk = pedir("ID Procesado (FK): ", tipo=int)
        if procesado_existe(cn, fk):
            break
        print("  -> ID Procesado no encontrado.")
    
    lote = pedir("Lote: ")
    nombre = pedir("Nombre Fresco: ")
    desc = pedir("Descripción: ")

    new_id = crear_producto_fresco(cn, lote, nombre, desc, fk)
    print(f"✅ Fresco creado (ID: {new_id}). Se guardará al confirmar.")

def menu_modificar_fresco(cn):
    """Menú para modificar fresco"""
    lista = listar_productos_frescos(cn)
    if not lista:
        print("No hay frescos para modificar.")
        return
    mostrar_catalogo_frescos(lista)

    cod = pedir("Introduce ID Fresco a editar: ", tipo=int)

    if not producto_fresco_existe(cn, cod):
        print("❌ Ese código no existe.")
        return

    datos = get_fresco(cn, cod)
    if not datos:
        print("❌ Error al recuperar datos.")
        return

    print(f"\nEditando Fresco {cod}:")
    lote = pedir_nuevo("Lote", datos['lote'])
    nom = pedir_nuevo("Nombre", datos['nombre'])
    desc = pedir_nuevo("Descripción", datos['descripcion'])
    
    fk = pedir_nuevo("ID Procesado", datos['cod_procesado'], transform=int)

    update_fresco(cn, cod, lote, nom, desc, fk)
    print("✅ Fresco actualizado. Se guardará al confirmar.")

def menu_productos(cn):
    """Menú del módulo de Productos"""
    while True:
        print("\n" + "="*50)
        print("MÓDULO: PRODUCTOS PROCESADOS Y FRESCOS")
        print("="*50)
        print("1. Listar Productos Procesados")
        print("2. Alta de Procesado")
        print("3. Modificar Procesado")
        print("4. Listar Productos Frescos")
        print("5. Alta de Fresco")
        print("6. Modificar Fresco")
        print("0. Volver al menú principal")
        print("="*50)
        
        opc = input("Elige opción: ").strip()
        
        savepoint_name = "pre_operacion"

        try:
            if opc == '1':
                mostrar_catalogo_procesados(listar_productos_procesados(cn))
            
            elif opc in ('2', '3', '5', '6'):
                with cn.cursor() as c:
                    c.execute(f"SAVEPOINT {savepoint_name}")
                
                if opc == '2':
                    menu_crear_procesado(cn)
                elif opc == '3':
                    menu_modificar_procesado(cn)
                elif opc == '5':
                    menu_crear_fresco(cn)
                elif opc == '6':
                    menu_modificar_fresco(cn)
            
            elif opc == '4':
                mostrar_catalogo_frescos(listar_productos_frescos(cn))

            elif opc == '0':
                break
            
            else:
                print("Opción incorrecta.")

        except KeyboardInterrupt:
            print("\n[!] Operación cancelada por el usuario.")
            try:
                with cn.cursor() as c:
                    c.execute(f"ROLLBACK TO {savepoint_name}")
                print("[i] Cambios de la última operación deshechos.")
            except oracledb.Error as rb_e:
                if "ORA-01086" not in str(rb_e):
                    print(f"❌ Error crítico: {rb_e}")
        
        except Exception as e:
            print(f"\n❌ Error en la operación: {e}")
            try:
                with cn.cursor() as c:
                    c.execute(f"ROLLBACK TO {savepoint_name}")
                print("[i] Cambios de la última operación deshechos.")
            except oracledb.Error as rb_e:
                if "ORA-01086" not in str(rb_e):
                    print(f"❌ Error crítico: {rb_e}")

# ========================================================================
# MÓDULO 3: VENTAS Y CLIENTES
# ========================================================================

def cliente_existe(cn, dni):
    """Verifica si existe un cliente"""
    with cn.cursor() as c:
        c.execute("SELECT 1 FROM Cliente WHERE DNI = :1", [dni])
        return c.fetchone() is not None

def crear_cliente(cn, dni, nombre, telefono, direccion):
    """Crea un nuevo cliente"""
    with cn.cursor() as c:
        c.execute("INSERT INTO Cliente (DNI, Nombre, Telefono, Direccion) VALUES (:1, :2, :3, :4)",
                  [dni, nombre, telefono, direccion])

def insertar_venta_y_get_id(cn, fecha, dni_cliente, estado):
    """Inserta una venta y devuelve su ID"""
    cur = cn.cursor()
    try:
        out = cur.var(int)
        cur.execute(
            "INSERT INTO Venta (Fecha, DNICliente, Estado_venta) "
            "VALUES (:1, :2, :3) RETURNING CodVenta INTO :4",
            [fecha, dni_cliente, estado, out]
        )
        return int(out.getvalue())
    except Exception:
        cur.execute(
            "INSERT INTO Venta (Fecha, DNICliente, Estado_venta) VALUES (:1, :2, :3)",
            [fecha, dni_cliente, estado]
        )
        cur.execute(
            "SELECT CodVenta FROM Venta "
            "WHERE ROWID = (SELECT MAX(ROWID) FROM Venta WHERE DNICliente = :1)",
            [dni_cliente]
        )
        row = cur.fetchone()
        if not row:
            raise RuntimeError("No se pudo recuperar CodVenta.")
        return int(row[0])
    finally:
        cur.close()

def insertar_detalle(cn, cod_venta, cod_proc, cantidad):
    """Inserta un detalle de venta"""
    with cn.cursor() as c:
        c.execute(
            "INSERT INTO DetalleVenta (CodVenta, CodProcesado, Cantidad) VALUES (:1, :2, :3)",
            [cod_venta, cod_proc, cantidad]
        )

def mostrar_catalogo_venta(prod_list):
    """Muestra catálogo para ventas"""
    print("\n=== Catálogo Productos Procesados ===")
    print("Idx | CodProcesado | Nombre                      | Precio | Peso(kg)")
    print("----+--------------+-----------------------------+--------+---------")
    for i, p in enumerate(prod_list, 1):
        print(f"{i:>3} | {p['cod_procesado']:>12} | {p['nombre']:<27} | "
              f"{p['precio']:>6.2f} | {p['peso']:>8.2f}")

def elegir_items(prod_list):
    """Permite elegir productos para una venta"""
    items = []
    print("\nAñade líneas (escribe CodProcesado). 'fin' para terminar.")
    while True:
        s = input("Producto [CodProcesado/'fin']: ").strip().lower()
        if s in ("fin", "f", ""):
            break
        
        try:
            cod = int(s)
            p = next((x for x in prod_list if x['cod_procesado'] == cod), None)
            if not p:
                print("  -> No existe ese código en el catálogo.")
                continue
        except ValueError:
            print("  -> Introduce un número válido.")
            continue
        
        try:
            cantidad = int(input("Cantidad (entero > 0): ").strip())
            if cantidad <= 0:
                raise ValueError
        except Exception:
            print("  -> Cantidad inválida.")
            continue
        
        items.append((p["cod_procesado"], cantidad))
    return items

def menu_ventas_clientes(cn):
    """Menú del módulo de Ventas y Clientes"""
    print("\n=== REGISTRAR VENTA ===")
    
    # 1) Datos de cliente
    dni = pedir_dni()
    nombre = pedir("Nombre: ")
    telefono = pedir("Teléfono: ")
    direccion = pedir("Dirección: ")

    # 2) Mostrar catálogo
    prod_list = listar_productos_procesados(cn)
    if not prod_list:
        print("No hay Productos Procesados disponibles.")
        return
    mostrar_catalogo_venta(prod_list)

    # 3) Elegir líneas
    items = elegir_items(prod_list)
    if not items:
        print("No se añadieron líneas. Operación cancelada.")
        return

    # 4) Estado de la venta
    estado = input("Estado de la venta [Pagada/Pendiente] (por defecto Pendiente): ").strip()
    if not estado:
        estado = "Pendiente"

    # 5) Transacción completa
    cliente_nuevo = False
    
    if not cliente_existe(cn, dni):
        crear_cliente(cn, dni, nombre, telefono, direccion)
        cliente_nuevo = True
        print(f"✓ Cliente {dni} creado.")
    
    cur = cn.cursor()
    try:
        cur.execute("SAVEPOINT sp_after_cliente")
        print("✓ Savepoint creado después del cliente.")
    finally:
        cur.close()

    try:
        cod_venta = insertar_venta_y_get_id(cn, date.today(), dni, estado)

        for cod_proc, cantidad in items:
            if not procesado_existe(cn, cod_proc):
                raise ValueError(f"El producto CodProcesado={cod_proc} ya no existe.")
            insertar_detalle(cn, cod_venta, cod_proc, cantidad)

        cn.commit()
        print(f"\n✅ Venta creada correctamente. CodVenta = {cod_venta}")
        if cliente_nuevo:
            print(f"✅ Cliente {dni} guardado en la base de datos.")
            
    except KeyboardInterrupt:
        cur = cn.cursor()
        try:
            cur.execute("ROLLBACK TO SAVEPOINT sp_after_cliente")
            cn.commit()
            if cliente_nuevo:
                print(f"\n[!] Venta cancelada. Cliente {dni} ha sido guardado.")
            else:
                print("\n[!] Venta cancelada por el usuario.")
        except Exception:
            cn.rollback()
            print("\n[!] Cancelado por el usuario. Se deshacen todos los cambios.")
        finally:
            cur.close()
        raise
    except Exception as e:
        cur = cn.cursor()
        try:
            cur.execute("ROLLBACK TO SAVEPOINT sp_after_cliente")
            cn.commit()
            if cliente_nuevo:
                print(f"\n❌ Error en la venta. Cliente {dni} ha sido guardado. Detalle: {e}")
            else:
                print(f"\n❌ Error en la venta. Detalle: {e}")
        except Exception:
            cn.rollback()
            print(f"\n❌ Error. Se deshacen todos los cambios. Detalle: {e}")
        finally:
            cur.close()

# ========================================================================
# MÓDULO 4: VIAJES Y TRANSPORTES
# ========================================================================

def empleado_por_dni(cn, dni):
    """Obtiene empleado por DNI"""
    sql = "SELECT DNIEmpleado, Telefono, Nombre, Edad FROM Empleado WHERE DNIEmpleado = :1"
    with cn.cursor() as c:
        c.execute(sql, [dni])
        row = c.fetchone()
        if not row:
            return None
        return {"dni": row[0], "telefono": row[1], "nombre": row[2], "edad": row[3]}

def transportista_existe(cn, dni):
    """Verifica si existe un transportista"""
    sql = "SELECT 1 FROM Transportista WHERE DNITransportista = :1"
    with cn.cursor() as c:
        c.execute(sql, [dni])
        return c.fetchone() is not None

def listar_camiones_libres(cn):
    """Lista camiones libres (no asignados)"""
    sql = """
    SELECT f.Matricula, f.Marca, f.Modelo, f.Tipo, f.Capacidad
    FROM Flota f
    WHERE NOT EXISTS (
        SELECT 1 FROM Conduce co WHERE co.Matricula = f.Matricula
    )
    ORDER BY f.Matricula
    """
    res = []
    with cn.cursor() as c:
        for row in c.execute(sql):
            res.append({
                "matricula": row[0],
                "marca": row[1],
                "modelo": row[2],
                "tipo": row[3],
                "capacidad": row[4],
            })
    return res

def listar_empleados(cn):
    """Lista todos los empleados"""
    sql = "SELECT DNIEmpleado, Nombre FROM Empleado ORDER BY DNIEmpleado"
    with cn.cursor() as c:
        c.execute(sql)
        rows = c.fetchall()

    if not rows:
        print("\n[!] No hay empleados en la tabla Empleado.")
        return

    print("\n=== Lista de empleados ===")
    print("DNI              | Nombre")
    print("-----------------+--------------------------")
    for dni, nombre in rows:
        print(f"{str(dni):<16} | {str(nombre)}")
    print("-----------------------------------------------\n")

def insertar_transportista(cn, emp, licencia):
    """Inserta un transportista"""
    sql = """
    INSERT INTO Transportista (DNITransportista, LICENCIA_CONDUCCION)
    VALUES (:1, :2)
    """
    with cn.cursor() as c:
        c.execute(sql, [emp["dni"], licencia])

def asignar_camion(cn, dni_transportista, matricula):
    """Asigna un camión a un transportista"""
    sql = "INSERT INTO Conduce (DNITransportista, Matricula) VALUES (:1, :2)"
    with cn.cursor() as c:
        c.execute(sql, [dni_transportista, matricula])

def elegir_camion(camiones):
    """Permite elegir un camión"""
    if not camiones:
        return None
    print("\n=== Camiones Libres ===")
    print("Idx | Matricula      | Marca         | Modelo        | Tipo         | Capacidad")
    print("----+----------------+---------------+---------------+--------------+----------")
    for i, c in enumerate(camiones, start=1):
        print(f"{i:>3} | {c['matricula']:<14} | {str(c['marca'] or '-'):<13} | "
              f"{str(c['modelo'] or '-'):<13} | {str(c['tipo'] or '-'):<12} | {str(c['capacidad'] or '-'):<8}")
    
    while True:
        s = input("Elige un camión [Idx] (o ENTER para cancelar): ").strip()
        if s == "":
            return None
        try:
            idx = int(s)
            if 1 <= idx <= len(camiones):
                return camiones[idx - 1]
        except ValueError:
            pass
        print("  -> Selección inválida.")

def menu_viajes_transportes(cn):
    """Menú del módulo de Viajes y Transportes"""
    print("\n=== REGISTRAR TRANSPORTISTA Y ASIGNAR CAMIÓN ===")

    listar_empleados(cn)

    dni = input("Introduce el DNI del empleado: ").strip()

    emp = empleado_por_dni(cn, dni)
    if not emp:
        print(f"❌ No existe empleado con DNI {dni}.")
        return

    if transportista_existe(cn, dni):
        print(f"❌ El empleado {dni} ya es Transportista.")
        return

    licencia = pedir("Código de licencia de conducción: ")

    libres = listar_camiones_libres(cn)
    if not libres:
        print("❌ No hay camiones libres para asignar.")
        return

    elegido = elegir_camion(libres)
    if not elegido:
        print("Operación cancelada por el usuario.")
        return

    try:
        with cn.cursor() as cur:
            cur.execute("SAVEPOINT sp_before_insert")

        insertar_transportista(cn, emp, licencia)
        asignar_camion(cn, emp["dni"], elegido["matricula"])

        cn.commit()
        print("\n✅ Transportista registrado y camión asignado correctamente.")
        print(f"   DNI: {emp['dni']}  | Nombre: {emp['nombre']}  | Camión: {elegido['matricula']}")
    except Exception as e:
        try:
            with cn.cursor() as cur:
                cur.execute("ROLLBACK TO SAVEPOINT sp_before_insert")
        except Exception:
            pass
        cn.rollback()
        print(f"\n❌ Error realizando la operación. Se deshacen los cambios. Detalle: {e}")

# ========================================================================
# MÓDULO 5: RRHH Y CURSOS
# ========================================================================

def crear_empleado(cn):
    """Crea un nuevo empleado"""
    print("\n=== CREAR NUEVO EMPLEADO ===")
    dni = input("DNI: ").strip()
    if not nif_valido(dni):
            while not nif_valido(dni):
                print("  -> DNI/NIF inválido (8 dígitos + letra correcta). Intenta de nuevo.")
                dni = input("DNI: ").strip()

    nombre = input("Nombre completo: ").strip()
    telefono = input("Teléfono: ").strip()
    edad = input("Edad: ").strip()

    if not dni or not nombre or not edad.isdigit():
        print("⚠️ Datos inválidos. Revisa los campos.")
        return

    try:
        cn.cursor().execute("""
            INSERT INTO Empleado (DNIEmpleado, Telefono, Nombre, Edad)
            VALUES (:dni, :telefono, :nombre, :edad)
        """, {"dni": dni, "telefono": telefono, "nombre": nombre, "edad": int(edad)})
        cn.commit()
        print("\n✅ Empleado creado correctamente.")
    except oracledb.IntegrityError:
        print("⚠️ Error: ya existe un empleado con ese DNI.")
    except Exception as e:
        print(f"❌ Error inesperado: {e}")

    except KeyboardInterrupt:
        if cn:
            cn.rollback()
        print("\n[!] Cancelado por el usuario. No se ha creado el empleado.")

def listar_empleados(cn):
    """Devuelve lista de empleados con datos completos"""
    sql = """
    SELECT DNIEmpleado, Nombre, Telefono, Edad FROM Empleado ORDER BY Nombre
    """
    try:
        res = []
        with cn.cursor() as c:
            for i, row in enumerate(c.execute(sql), start=1):
                res.append({
                    "num": i,
                    "dni": row[0],
                    "nombre": row[1],
                    "telefono": row[2] if row[2] is not None else "Sin teléfono",
                    "edad": int(row[3]) if row[3] is not None else None,
                })
        return res
    except Exception as e:
         print("❌ Error al listar empleados:", e)
         print()

def mostrar_empleados(lista_empleados):
    """Muestra empleados en formato tabla"""
    print("\n" + "="*65)
    print("      🧾 SISTEMA DE GESTIÓN DE EMPLEADOS - ORACLE DB")
    print("="*65 + "\n")

    if not lista_empleados:
        print("⚠️  No hay empleados registrados.\n")
        return

    header = f"{'#':<4} {'DNI':<12} {'Nombre':<25} {'Teléfono':<15} {'Edad':<4}"
    print(header)
    print("-"*65)

    for emp in lista_empleados:
        telefono = emp['telefono'] if emp['telefono'] else "Sin teléfono"
        edad = emp['edad'] if emp['edad'] is not None else "-"
        print(f"{emp['num']:<4} {emp['dni']:<12} {emp['nombre']:<25} {telefono:<15} {edad:<4}")

    print("\n✅ Datos cargados correctamente.\n")

def borrar_empleado(cn):
    """Borra un empleado y lo elimina de transportistas si es necesario"""
    print("\n=== BORRAR EMPLEADO ===")
    dni = input("DNI del empleado a borrar: ").strip().upper()

    if not dni:
        print("⚠️ Debes introducir un DNI.")
        return

    if not nif_valido(dni):
            while not nif_valido(dni):
                print("  -> DNI/NIF inválido (8 dígitos + letra correcta). Intenta de nuevo.")
                dni = input("DNI: ").strip()

    try:
        with cn.cursor() as cursor:
            # Verificar si el empleado existe
            cursor.execute("SELECT Nombre FROM Empleado WHERE DNIEmpleado = :dni", {"dni": dni})
            resultado = cursor.fetchone()

            if not resultado:
                print("❌ No existe ningún empleado con ese DNI.")
                return

            nombre_empleado = resultado[0]

            # Buscar al empleado en la lista de transportistas para borrarlo de esta tabla primero
            cursor.execute("SELECT Nombre FROM Transportista WHERE DNITransportista = :dni", {"dni": dni})
            resultado2 = cursor.fetchone()

            if resultado2:
                print(f"Borrando a {nombre_empleado} de la lista de transportistas...")
                cursor.execute("DELETE FROM Transportista WHERE DNITransportista = :dni", {"dni": dni})
                print(f"✅ Empleado {nombre_empleado} borrado de la lista de transportistas correctamente.")

            # Confirmar borrado
            confirmar = input(f"¿Estás seguro de borrar a {nombre_empleado} (DNI: {dni}) por completo? (s/N): ").strip().lower()

            if confirmar == 's' or confirmar == 'si':
                cursor.execute("DELETE FROM Empleado WHERE DNIEmpleado = :dni", {"dni": dni})
                cn.commit()
                print(f"✅ Empleado {nombre_empleado} borrado correctamente.")
            else:
                print("❌ Eliminación cancelada. El empleado solo se ha borrado de la lista de transportistas (si estaba)")
                cn.commit()

    except Exception as e:
        print(f"❌ Error al borrar empleado: {e}")
        cn.rollback()
    except KeyboardInterrupt:
        if cn:
            cn.rollback()
        print("\n[!] Cancelado por el usuario. No hay modificaciones.")

def modificar_empleado(cn):
    """Modifica los datos de un empleado"""
    print("\n=== MODIFICAR EMPLEADO ===")
    dni = input("DNI del empleado a modificar: ").strip().upper()

    if not dni:
        print("⚠️ Debes introducir un DNI.")
        return

    try:
        with cn.cursor() as cursor:
            # Verificar si el empleado existe y obtener datos actuales
            cursor.execute("""
                SELECT DNIEmpleado, Nombre, Telefono, Edad
                FROM Empleado WHERE DNIEmpleado = :dni
            """, {"dni": dni})
            resultado = cursor.fetchone()

            if not resultado:
                print("❌ No existe ningún empleado con ese DNI.")
                return

            dni_actual, nombre_actual, telefono_actual, edad_actual = resultado

            # Mostrar datos actuales
            print(f"\n📋 Datos actuales del empleado:")
            print(f"   DNI: {dni_actual}")
            print(f"   Nombre: {nombre_actual}")
            print(f"   Teléfono: {telefono_actual or 'No tiene'}")
            print(f"   Edad: {edad_actual or 'No registrada'}")

            # Solicitar nuevos datos (dejar en blanco para mantener el actual)
            print(f"\n💡 Introduce los nuevos datos (deja en blanco para mantener el valor actual):")

            nuevo_nombre = input(f"Nuevo nombre [{nombre_actual}]: ").strip()
            nuevo_telefono = input(f"Nuevo teléfono [{telefono_actual or 'No tiene'}]: ").strip()
            nueva_edad = input(f"Nueva edad [{edad_actual or 'No registrada'}]: ").strip()

            # Preparar datos para la actualización
            datos_actualizados = {"dni": dni}
            campos_actualizar = []

            if nuevo_nombre:
                campos_actualizar.append("Nombre = :nombre")
                datos_actualizados["nombre"] = nuevo_nombre
            else:
                datos_actualizados["nombre"] = nombre_actual

            if nuevo_telefono:
                if nuevo_telefono.lower() == "none" or nuevo_telefono == "":
                    campos_actualizar.append("Telefono = NULL")
                else:
                    campos_actualizar.append("Telefono = :telefono")
                    datos_actualizados["telefono"] = nuevo_telefono
            else:
                datos_actualizados["telefono"] = telefono_actual

            if nueva_edad:
                if nueva_edad.isdigit():
                    campos_actualizar.append("Edad = :edad")
                    datos_actualizados["edad"] = int(nueva_edad)
                else:
                    print("⚠️ La edad debe ser un número. Se mantendrá la edad actual.")
                    datos_actualizados["edad"] = edad_actual
            else:
                datos_actualizados["edad"] = edad_actual

            # Si no hay cambios, salir
            if not campos_actualizar:
                print("ℹ️ No se realizaron cambios.")
                return

            # Ejecutar la actualización
            sql = f"UPDATE Empleado SET {', '.join(campos_actualizar)} WHERE DNIEmpleado = :dni"
            cursor.execute(sql, datos_actualizados)
            cn.commit()

            print("✅ Empleado actualizado correctamente.")

    except Exception as e:
        print(f"❌ Error al modificar empleado: {e}")
        cn.rollback()
    except KeyboardInterrupt:
        if cn:
            cn.rollback()
        print("\n[!] Cancelado por el usuario. No hay modificaciones.")

def crear_curso_formacion(cn):
    """Crea un nuevo curso de formación"""
    print("\n=== CREAR CURSO DE FORMACIÓN ===")

    try:
        with cn.cursor() as cursor:
            # Solicitar datos del curso
            print("\n📅 Fechas del curso:")
            f_inicio = input("Fecha de inicio (YYYY-MM-DD): ").strip()
            f_fin = input("Fecha de fin (YYYY-MM-DD): ").strip()
            coste = input("Coste del curso: ").strip()

            # Validaciones básicas
            if not f_inicio or not f_fin:
                print("❌ Las fechas son obligatorias.")
                return

            try:
                coste_num = float(coste) if coste else 0.0
                if coste_num < 0:
                    print("❌ El coste no puede ser negativo.")
                    return
            except ValueError:
                print("❌ El coste debe ser un número válido.")
                return

            # Crear el curso
            cursor.execute("""
                INSERT INTO Cursos (F_inicio, F_fin, Coste)
                VALUES (TO_DATE(:inicio, 'YYYY-MM-DD'), TO_DATE(:fin, 'YYYY-MM-DD'), :coste)
            """, {"inicio": f_inicio, "fin": f_fin, "coste": coste_num})

            # Obtener el código del curso recién creado
            cursor.execute("SELECT CodCurso FROM Cursos WHERE ROWNUM = 1 ORDER BY CodCurso DESC")
            cod_curso = cursor.fetchone()[0]

            print(f"✅ Curso creado con código: {cod_curso}")
            cursor.execute("SAVEPOINT sp_curso_creado")
            print("✓ Savepoint creado después del cliente.")

            try:
                empleados_asignados = aniadir_participantes(cn, cod_curso)
            except KeyboardInterrupt:
                print("❌ Asignación abortada")
                empleados_asignados = []
                cursor.execute("ROLLBACK TO SAVEPOINT sp_curso_creado")

            # Confirmar todos los cambios
            cn.commit()

            # Resumen final
            print(f"\n🎉 CURSO CREADO EXITOSAMENTE")
            print(f"📋 Código del curso: {cod_curso}")
            print(f"📅 Fechas: {f_inicio} a {f_fin}")
            print(f"💰 Coste: {coste_num}€")
            print(f"👥 Empleados asignados: {len(empleados_asignados)}")

            if empleados_asignados:
                print("\nLista de empleados asignados:")
                for dni, nombre in empleados_asignados:
                    print(f"  - {nombre} ({dni})")
            else:
                print("ℹ️ No se asignaron empleados al curso.")

    except oracledb.DatabaseError as e:
        error, = e.args
        if error.code == 2290:  # Violación de CHECK constraint
            print("❌ Error en las fechas: la fecha de fin debe ser posterior a la de inicio")
        else:
            print(f"❌ Error de base de datos: {error.message}")
        cn.rollback()
    except Exception as e:
        print(f"❌ Error inesperado: {e}")
        cn.rollback()
    except KeyboardInterrupt:
        if cn:
            cn.rollback()
        print("\n[!] Cancelado por el usuario. No se ha creado el curso.")

def listar_cursos_empleados(cn):
    """Lista todos los cursos con sus empleados asignados"""
    print("\n=== LISTA DE CURSOS Y EMPLEADOS ===")

    try:
        with cn.cursor() as cursor:
            # Obtener todos los cursos
            cursor.execute("""
                SELECT CodCurso, F_inicio, F_fin, Coste
                FROM Cursos
                ORDER BY F_inicio DESC
            """)
            cursos = cursor.fetchall()

            if not cursos:
                print("No hay cursos registrados.")
                return

            for cod_curso, f_inicio, f_fin, coste in cursos:
                print(f"\n📚 CURSO {cod_curso}:")
                print(f"   📅 {f_inicio.strftime('%d/%m/%Y')} - {f_fin.strftime('%d/%m/%Y')}")
                print(f"   💰 {coste or 0}€")

                # Obtener empleados de este curso
                cursor.execute("""
                    SELECT e.DNIEmpleado, e.Nombre
                    FROM Cursa c
                    JOIN Empleado e ON c.DNIEmpleado = e.DNIEmpleado
                    WHERE c.CodCurso = :curso
                    ORDER BY e.Nombre
                """, {"curso": cod_curso})

                empleados = cursor.fetchall()

                if empleados:
                    print("   👥 Empleados inscritos:")
                    for dni, nombre in empleados:
                        print(f"      - {nombre} ({dni})")
                else:
                    print("   ℹ️ Sin empleados asignados")

    except Exception as e:
        print(f"❌ Error al listar cursos: {e}")

def comprobar_curso(cn):
    """Muestra información de un curso específico"""
    try:
        with cn.cursor() as cursor:
            # Primero mostrar los cursos disponibles
            cursor.execute("""
                SELECT CodCurso, F_inicio, F_fin, Coste
                FROM Cursos
                ORDER BY F_inicio DESC
            """)
            cursos = cursor.fetchall()

            if not cursos:
                print("❌ No hay cursos disponibles.")
                return

            print("\n📚 CURSOS DISPONIBLES:")
            for cod_curso, f_inicio, f_fin, coste in cursos:
                print(f"  {cod_curso}: {f_inicio.strftime('%d/%m/%Y')} - {f_fin.strftime('%d/%m/%Y')} | {coste or 0}€")

            # Seleccionar curso
            try:
                cod_curso = int(input("\n🔢 Código del curso: ").strip())
            except ValueError:
                print("❌ El código del curso debe ser un número.")
                return

            # Verificar que el curso existe
            cursor.execute("""
                SELECT CodCurso, F_inicio, F_fin
                FROM Cursos
                WHERE CodCurso = :curso
            """, {"curso": cod_curso})

            curso = cursor.fetchone()
            if not curso:
                print(f"❌ No existe el curso con código {cod_curso}")
                return

            print(f"\n✅ Curso seleccionado: {curso[1].strftime('%d/%m/%Y')} - {curso[2].strftime('%d/%m/%Y')}")

            # Mostrar empleados ya asignados a este curso
            cursor.execute("""
                SELECT e.DNIEmpleado, e.Nombre
                FROM Cursa c
                JOIN Empleado e ON c.DNIEmpleado = e.DNIEmpleado
                WHERE c.CodCurso = :curso
                ORDER BY e.Nombre
            """, {"curso": cod_curso})

            empleados_asignados = cursor.fetchall()

            if empleados_asignados:
                print("\n👥 EMPLEADOS YA ASIGNADOS:")
                for dni, nombre in empleados_asignados:
                    print(f"  - {nombre} ({dni})")
            else:
                print("\nℹ️ Este curso no tiene empleados asignados aún.")
            return cod_curso

    except oracledb.DatabaseError as e:
        error, = e.args
        print(f"❌ Error de base de datos: {error.message}")
        cn.rollback()
    except Exception as e:
        print(f"❌ Error inesperado: {e}")
        cn.rollback()

def aniadir_participantes(cn, cod_curso):
    """Añade empleados a un curso existente"""
    print("\n=== AÑADIR EMPLEADOS A CURSO EXISTENTE ===")
    try:
        with cn.cursor() as cursor:

            # Añadir nuevos empleados
            print("\n➕ AÑADIR EMPLEADOS:")
            empleados_nuevos = []

            while True:
                dni = input("\nDNI del empleado a añadir (dejar vacío para terminar): ").strip().upper()

                if not dni:
                    break

                # Verificar que el empleado existe
                cursor.execute("SELECT Nombre FROM Empleado WHERE DNIEmpleado = :dni", {"dni": dni})
                empleado = cursor.fetchone()

                if not empleado:
                    print(f"❌ No existe empleado con DNI: {dni}")
                    continue

                nombre_empleado = empleado[0]

                # Verificar que no esté ya asignado a este curso
                cursor.execute("""
                    SELECT 1 FROM Cursa
                    WHERE CodCurso = :curso AND DNIEmpleado = :dni
                """, {"curso": cod_curso, "dni": dni})

                if cursor.fetchone():
                    print(f"⚠️ {nombre_empleado} ya está asignado a este curso")
                    continue

                # Asignar empleado al curso
                cursor.execute("""
                    INSERT INTO Cursa (CodCurso, DNIEmpleado)
                    VALUES (:curso, :dni)
                """, {"curso": cod_curso, "dni": dni})

                empleados_nuevos.append((dni, nombre_empleado))
                print(f"✅ {nombre_empleado} añadido al curso")

            # Confirmar cambios
            if empleados_nuevos:
                cn.commit()
                print(f"\n🎉 OPERACIÓN COMPLETADA")
                print(f"📋 Curso: {cod_curso}")
                print(f"👥 Empleados añadidos: {len(empleados_nuevos)}")

                for dni, nombre in empleados_nuevos:
                    print(f"  - {nombre} ({dni})")

                # Mostrar total de empleados en el curso
                cursor.execute("""
                    SELECT COUNT(*) FROM Cursa WHERE CodCurso = :curso
                """, {"curso": cod_curso})
                total_empleados = cursor.fetchone()[0]
                print(f"\n📊 Total de empleados en el curso: {total_empleados}")
            else:
                print("\nℹ️ No se añadió ningún empleado nuevo.")
                cn.rollback()
            return empleados_nuevos

    except oracledb.IntegrityError as e:
        print(f"❌ Error de integridad: {e}")
        cn.rollback()
    except Exception as e:
        print(f"❌ Error al asignar empleado: {e}")
        cn.rollback()
    except KeyboardInterrupt:
        if cn:
            cn.rollback()
        print("\n[!] Cancelado por el usuario. No se han añadido participantes.")

def borrar_curso(cn):
    """Borra un curso de formación"""
    print("\n=== BORRAR CURSO DE FORMACIÓN ===")

    try:
        with cn.cursor() as cursor:
            # Mostrar cursos disponibles
            cursor.execute("""
                SELECT CodCurso, F_inicio, F_fin, Coste
                FROM Cursos
                ORDER BY F_inicio DESC
            """)
            cursos = cursor.fetchall()

            if not cursos:
                print("❌ No hay cursos registrados.")
                return

            print("\n📚 CURSOS DISPONIBLES:")
            for cod_curso, f_inicio, f_fin, coste in cursos:
                # Contar empleados asignados
                cursor.execute("SELECT COUNT(*) FROM Cursa WHERE CodCurso = :curso", {"curso": cod_curso})
                num_empleados = cursor.fetchone()[0]
                print(f"  {cod_curso}: {f_inicio.strftime('%d/%m/%Y')} - {f_fin.strftime('%d/%m/%Y')} | {num_empleados} empleados")

            # Seleccionar curso
            try:
                cod_curso = int(input("\n🔢 Código del curso a borrar: ").strip())
            except ValueError:
                print("❌ El código del curso debe ser un número.")
                return

            # Verificar que el curso existe y obtener info
            cursor.execute("""
                SELECT c.CodCurso, c.F_inicio, c.F_fin, c.Coste,
                       COUNT(cu.DNIEmpleado) as num_empleados
                FROM Cursos c
                LEFT JOIN Cursa cu ON c.CodCurso = cu.CodCurso
                WHERE c.CodCurso = :curso
                GROUP BY c.CodCurso, c.F_inicio, c.F_fin, c.Coste
            """, {"curso": cod_curso})

            curso_info = cursor.fetchone()
            if not curso_info:
                print(f"❌ No existe el curso con código {cod_curso}")
                return

            cod_curso, f_inicio, f_fin, coste, num_empleados = curso_info

            # Mostrar información del curso
            print(f"\n📋 INFORMACIÓN DEL CURSO:")
            print(f"   Código: {cod_curso}")
            print(f"   Fechas: {f_inicio.strftime('%d/%m/%Y')} - {f_fin.strftime('%d/%m/%Y')}")
            print(f"   Coste: {coste or 0}€")
            print(f"   Empleados asignados: {num_empleados}")

            # Confirmación EXTRA por seguridad (debido al CASCADE)
            confirmar = input(f"\n🚨 ¿ESTÁS SEGURO de borrar este curso y sus {num_empleados} asignaciones? (escribe 'BORRAR' para confirmar): ").strip()

            if confirmar == "BORRAR":
                # Borrar el curso (CASCADE eliminará automáticamente las entradas en Cursa)
                cursor.execute("DELETE FROM Cursos WHERE CodCurso = :curso", {"curso": cod_curso})
                cn.commit()
                print(f"✅ Curso {cod_curso} borrado correctamente.")
                print(f"📝 Se eliminaron {num_empleados} asignaciones de empleados.")
            else:
                print("❌ Operación cancelada.")

    except oracledb.IntegrityError as e:
        print(f"❌ Error de integridad referencial: {e}")
        cn.rollback()
    except Exception as e:
        print(f"❌ Error al borrar curso: {e}")
        cn.rollback()
    except KeyboardInterrupt:
        if cn:
            cn.rollback()
        print("\n[!] Cancelado por el usuario. No se ha borrado el curso.")

def modificar_curso(cn):
    """Modifica un curso de formación"""
    print("\n=== MODIFICAR CURSO DE FORMACIÓN ===")

    try:
        with cn.cursor() as cursor:
            # Mostrar cursos disponibles
            cursor.execute("""
                SELECT CodCurso, F_inicio, F_fin, Coste
                FROM Cursos
                ORDER BY F_inicio DESC
            """)
            cursos = cursor.fetchall()

            if not cursos:
                print("❌ No hay cursos registrados.")
                return

            print("\n📚 CURSOS DISPONIBLES:")
            for cod_curso, f_inicio, f_fin, coste in cursos:
                print(f"  {cod_curso}: {f_inicio.strftime('%d/%m/%Y')} - {f_fin.strftime('%d/%m/%Y')} | {coste or 0}€")

            # Seleccionar curso
            try:
                cod_curso = int(input("\n🔢 Código del curso a modificar: ").strip())
            except ValueError:
                print("❌ El código del curso debe ser un número.")
                return

            # Obtener datos actuales del curso
            cursor.execute("""
                SELECT CodCurso, F_inicio, F_fin, Coste
                FROM Cursos
                WHERE CodCurso = :curso
            """, {"curso": cod_curso})

            curso_actual = cursor.fetchone()
            if not curso_actual:
                print(f"❌ No existe el curso con código {cod_curso}")
                return

            cod_curso, f_inicio_actual, f_fin_actual, coste_actual = curso_actual

            # Mostrar datos actuales
            print(f"\n📋 DATOS ACTUALES DEL CURSO {cod_curso}:")
            print(f"   Fecha inicio: {f_inicio_actual.strftime('%Y-%m-%d')}")
            print(f"   Fecha fin: {f_fin_actual.strftime('%Y-%m-%d')}")
            print(f"   Coste: {coste_actual or 0}")

            # Solicitar nuevos datos (dejar vacío para mantener actual)
            print(f"\n💡 Introduce nuevos datos (dejar vacío para mantener valor actual):")

            nuevo_inicio = input(f"Nueva fecha inicio [{f_inicio_actual.strftime('%Y-%m-%d')}]: ").strip()
            nuevo_fin = input(f"Nueva fecha fin [{f_fin_actual.strftime('%Y-%m-%d')}]: ").strip()
            nuevo_coste = input(f"Nuevo coste [{coste_actual or 0}]: ").strip()

            # Preparar datos para UPDATE
            datos_actualizados = {"curso": cod_curso}
            campos_actualizar = []

            # Fecha inicio
            if nuevo_inicio:
                campos_actualizar.append("F_inicio = TO_DATE(:inicio, 'YYYY-MM-DD')")
                datos_actualizados["inicio"] = nuevo_inicio
            else:
                datos_actualizados["inicio"] = f_inicio_actual.strftime('%Y-%m-%d')

            # Fecha fin
            if nuevo_fin:
                campos_actualizar.append("F_fin = TO_DATE(:fin, 'YYYY-MM-DD')")
                datos_actualizados["fin"] = nuevo_fin
            else:
                datos_actualizados["fin"] = f_fin_actual.strftime('%Y-%m-%d')

            # Coste
            if nuevo_coste:
                try:
                    coste_num = float(nuevo_coste) if nuevo_coste else coste_actual
                    if coste_num < 0:
                        print("❌ El coste no puede ser negativo.")
                        return
                    campos_actualizar.append("Coste = :coste")
                    datos_actualizados["coste"] = coste_num
                except ValueError:
                    print("❌ El coste debe ser un número válido.")
                    return
            else:
                datos_actualizados["coste"] = coste_actual

            # Si no hay cambios
            if not campos_actualizar:
                print("ℹ️ No se realizaron cambios.")
                return

            # Ejecutar UPDATE
            sql = f"UPDATE Cursos SET {', '.join(campos_actualizar)} WHERE CodCurso = :curso"
            cursor.execute(sql, datos_actualizados)
            cn.commit()

            print(f"✅ Curso {cod_curso} modificado correctamente.")

            # Mostrar datos actualizados
            cursor.execute("SELECT F_inicio, F_fin, Coste FROM Cursos WHERE CodCurso = :curso", {"curso": cod_curso})
            curso_actualizado = cursor.fetchone()
            print(f"\n📋 DATOS ACTUALIZADOS:")
            print(f"   Fecha inicio: {curso_actualizado[0].strftime('%Y-%m-%d')}")
            print(f"   Fecha fin: {curso_actualizado[1].strftime('%Y-%m-%d')}")
            print(f"   Coste: {curso_actualizado[2] or 0}")

    except oracledb.DatabaseError as e:
        error, = e.args
        if error.code == 2290:  # Violación de CHECK constraint
            print("❌ Error: la fecha de fin debe ser posterior a la de inicio")
        else:
            print(f"❌ Error de base de datos: {error.message}")
        cn.rollback()
    except Exception as e:
        print(f"❌ Error al modificar curso: {e}")
        cn.rollback()
    except KeyboardInterrupt:
        if cn:
            cn.rollback()
        print("\n[!] Cancelado por el usuario. No se han modificado los datos.")

def menu_rrhh_cursos(cn):
    """Menú del módulo de RRHH y Cursos"""
    while True:
        print("\n" + "="*60)
        print("MÓDULO: RECURSOS HUMANOS Y CURSOS FORMATIVOS")
        print("="*60)
        print("1. Gestión de Empleados")
        print("2. Gestión de Cursos Formativos")
        print("3. Añadir participantes a un curso")
        print("0. Volver al menú principal")

        opcion = input("Elige opción: ").strip()

        if opcion == "1":
            menu_empleados(cn)
        elif opcion == "2":
            menu_cursos(cn)
        elif opcion == "3":
            cod_curso = comprobar_curso(cn)
            if cod_curso:
                aniadir_participantes(cn, cod_curso)
        elif opcion == "0":
            break
        else:
            print("❌ Opción no válida. Intenta de nuevo.")

def menu_empleados(cn):
    """Submenú de gestión de empleados"""
    while True:
        print("\n" + "="*50)
        print("GESTIÓN DE EMPLEADOS")
        print("="*50)
        print("1. Crear empleado")
        print("2. Listar empleados")
        print("3. Borrar empleado")
        print("4. Modificar empleado")
        print("0. Volver")

        opcion = input("Elige opción: ").strip()
        if opcion == "1":
            crear_empleado(cn)
        elif opcion == "2":
            empleados = listar_empleados(cn)
            mostrar_empleados(empleados)
        elif opcion == "3":
            borrar_empleado(cn)
        elif opcion == "4":
            modificar_empleado(cn)
        elif opcion == "0":
            break
        else:
            print("❌ Opción no válida. Intenta de nuevo.")

def menu_cursos(cn):
    """Submenú de gestión de cursos"""
    while True:
        print("\n" + "="*50)
        print("GESTIÓN DE CURSOS FORMATIVOS")
        print("="*50)
        print("1. Crear curso de formación")
        print("2. Listar cursos y empleados")
        print("3. Borrar curso")
        print("4. Modificar curso")
        print("0. Volver")

        opcion = input("Elige opción: ").strip()
        if opcion == "1":
            crear_curso_formacion(cn)
        elif opcion == "2":
            listar_cursos_empleados(cn)
        elif opcion == "3":
            borrar_curso(cn)
        elif opcion == "4":
            modificar_curso(cn)
        elif opcion == "0":
            break
        else:
            print("❌ Opción no válida. Intenta de nuevo.")
# ========================================================================
# MENÚ PRINCIPAL
# ========================================================================

def menu_principal():
    """Menú principal del sistema unificado"""
    killer = GracefulKiller()
    cn = None
    
    try:
        cn = get_conn()
        print(f"\n✓ Conexión establecida correctamente")
        print(f"✓ Usuario: {USER}")
        if CURRENT_SCHEMA:
            print(f"✓ Schema: {CURRENT_SCHEMA}")
        
        while True:
            print("\n" + "="*60)
            print("     SISTEMA UNIFICADO DE GESTIÓN - PESCANOVA")
            print("="*60)
            print(" 1. Ingresos y Gastos")
            print(" 2. Productos (Procesados y Frescos)")
            print(" 3. Ventas y Clientes")
            print(" 4. Viajes y Transportes")
            print(" 5. RRHH y Cursos")
            print(" 0. Salir")
            print("="*60)
            
            opcion = input("Elige un módulo: ").strip()
            
            try:
                if opcion == '1':
                    menu_ingresos_gastos(cn)
                elif opcion == '2':
                    menu_productos(cn)
                elif opcion == '3':
                    menu_ventas_clientes(cn)
                elif opcion == '4':
                    menu_viajes_transportes(cn)
                elif opcion == '5':
                    menu_rrhh_cursos(cn)
                elif opcion == '0':
                    print("\n¡Hasta luego!")
                    break
                else:
                    print("Opción no válida.")
            
            except KeyboardInterrupt:
                print("\n[!] Operación cancelada. Volviendo al menú principal...")
                if cn:
                    cn.rollback()
            except Exception as e:
                print(f"\n❌ Error: {e}")
                if cn:
                    cn.rollback()
    
    except KeyboardInterrupt:
        print("\n[!] Programa interrumpido por el usuario.")
    
    except Exception as e:
        print(f"\n❌ Error fatal: {e}")
    
    finally:
        if cn:
            cn.close()
            print("✓ Conexión cerrada.")
        killer.restore()

# ========================================================================
# PUNTO DE ENTRADA
# ========================================================================

if __name__ == "__main__":
    try:
        menu_principal()
    except KeyboardInterrupt:
        print("\n[!] Programa terminado.")
        sys.exit(0)
