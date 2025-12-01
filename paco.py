# -- coding: utf-8 --
import oracledb
import sys
from datetime import date

# ========= CONFIGURACIÓN =========
USER = "x7771426"  # <--- CAMBIA ESTO SI ES NECESARIO
PASSWORD = USER
HOST = "oracle0.ugr.es"
PORT = 1521
SERVICE_NAME = "practbd"

# ========= CONEXIÓN =========
def get_conn():
    dsn = f"{HOST}:{PORT}/{SERVICE_NAME}"
    try:
        cn = oracledb.connect(user=USER, password=PASSWORD, dsn=dsn)
        # [TEORIA Pág 20]: Desactivamos autocommit para manejar 
        # manualmente el inicio y fin de la transacción.
        cn.autocommit = False  
        return cn
    except oracledb.Error as e:
        print(f"Error crítico conectando a Oracle: {e}")
        sys.exit(1)

# ========= UTILIDADES =========
def pedir(texto, tipo=str):
    while True:
        val = input(texto).strip()
        if not val:
            print("  -> Campo obligatorio.")
            continue
        try:
            return tipo(val)
        except ValueError:
            print(f"  -> Valor incorrecto.")

# ========= DAO: LECTURA =========
def listar_ingresos(cn):
    sql = "SELECT CodIngreso, Concepto FROM Ingreso ORDER BY CodIngreso"
    print("\n=== LISTADO DE INGRESOS ===")
    with cn.cursor() as c:
        for row in c.execute(sql):
            print(f"ID: {row[0]} | Concepto: {row[1]}")

def listar_gastos(cn):
    """Muestra gastos y quién los cobra (LEFT JOIN por si acaso)."""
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
            # Convertimos el importe a float nativo si es un Decimal de Oracle, o lo manejamos como float
            importe_val = float(row[2]) if row[2] is not None else 0.0
            importe = f"{importe_val:.2f}€"
            dni_emp = row[4] if row[4] else "SIN ASIGNAR"
            print(f"{row[0]:<5} | {row[1]:<15} | {importe:<9} | {dni_emp:<15} | {row[3]}")

# ========= FUNCIONES DE BORRADO =========
def borrar_ingreso_demo_rollback(cn):
    """
    Demuestra el uso de ROLLBACK estándar [Pág 21].
    Borra un dato 'temporalmente' y permite al usuario deshacer la acción.
    """
    listar_ingresos(cn)
    try:
        id_ing = int(input("\nID Ingreso a borrar (0 para salir): "))
        if id_ing == 0: return
    except ValueError: return

    cur = cn.cursor()
    try:
        # 1. Verificamos que existe
        cur.execute("SELECT Concepto FROM Ingreso WHERE CodIngreso=:1", [id_ing])
        row = cur.fetchone()
        if not row:
            print("Error: No existe ese ingreso.")
            return

        # 2. Ejecutamos el DELETE (DML inicia transacción [Pág 20])
        cur.execute("DELETE FROM Ingreso WHERE CodIngreso=:1", [id_ing])
        
        print(f"\nATENCION! El ingreso '{row[0]}' ha sido eliminado de la memoria temporal.")
        print("   (Si consultas la BD desde otra sesión, el dato seguiría ahí hasta el commit)")
        
        # 3. Preguntamos confirmación
        confirmacion = input("¿Confirmar borrado definitivamente? (s/n): ").lower()

        if confirmacion == 's':
            cn.commit() # [Pág 21] Hace los cambios permanentes
            print("COMMIT ejecutado. El dato ha desaparecido para siempre.")
        else:
            cn.rollback() # [Pág 21] Deshace todo desde el inicio de la transacción
            print("ROLLBACK ejecutado. La operación de borrado se ha cancelado.")
            print("   Si listas de nuevo, verás que el ingreso sigue ahí.")

    except Exception as e:
        cn.rollback() # En caso de error técnico, deshacemos siempre
        print(f"Error tecnico: {e}")
    finally:
        cur.close()

def borrar_gasto(cn):
    """Borra un gasto y su referencia en la tabla Cobra."""
    listar_gastos(cn)
    try:
        id_gasto = int(input("\nID Gasto a borrar (0 para salir): "))
        if id_gasto == 0: return
    except ValueError: return

    cur = cn.cursor()
    try:
        # Verificamos existencia
        cur.execute("SELECT Destinatario, Importe FROM Gasto WHERE CodGasto=:1", [id_gasto])
        row = cur.fetchone()
        if not row:
            print("Error: No existe ese gasto.")
            return
        
        print(f"\nVas a borrar el gasto de '{row[0]}' por valor de {row[1]} euros.")
        confirmacion = input("¿Confirmar borrado definitivamente? (s/n): ").lower()

        if confirmacion == 's':
            # Primero borramos de Cobra (FK) y luego de Gasto
            cur.execute("DELETE FROM Cobra WHERE CodGasto=:1", [id_gasto])
            cur.execute("DELETE FROM Gasto WHERE CodGasto=:1", [id_gasto])
            cn.commit()
            print("COMMIT ejecutado. Gasto eliminado correctamente.")
        else:
            cn.rollback() # Por seguridad limpiamos cualquier bloqueo
            print("Operación cancelada.")

    except Exception as e:
        cn.rollback()
        print(f"Error tecnico al borrar gasto: {e}")
    finally:
        cur.close()

# ========= AUXILIARES PARA EJEMPLO 2 =========
def empleado_existe(cn, dni):
    with cn.cursor() as c:
        c.execute("SELECT 1 FROM Empleado WHERE DNIEmpleado = :1", [dni])
        return c.fetchone() is not None

def crear_empleado(cn, dni):
    nombre = input("   Nombre nuevo empleado: ")
    # Datos dummy para ir rápido
    with cn.cursor() as c:
        c.execute("INSERT INTO Empleado (DNIEmpleado, Nombre, Telefono, Edad) VALUES (:1, :2, '000000000', 30)",
                  [dni, nombre])

# ========= EJEMPLO 2: USO DE SAVEPOINT (Puntos de control) =========
def registrar_gasto_con_savepoint_explicado(cn):
    """
    Implementa SAVEPOINT y ROLLBACK TO [Pág 23].
    """
    print("\n=== LABORATORIO DE SAVEPOINTS ===")
    print("Objetivo: Crear un empleado nuevo y asignarle un gasto.")
    print("          Si el gasto falla, NO queremos borrar al empleado creado.")
    
    # Pedimos ID (DNI)
    dni = input("DNI Empleado (ID): ").strip().upper()
    
    cur = cn.cursor()
    
    try:
        # PASO 1: Crear Empleado (si no existe)
        empleado_nuevo = False
        if not empleado_existe(cn, dni):
            crear_empleado(cn, dni)
            empleado_nuevo = True
            print(f"   [1/4] Empleado {dni} insertado en memoria.")
        else:
            print(f"   [1/4] El empleado ya existía.")

        # PASO 2: ESTABLECER SAVEPOINT [Pág 23]
        cur.execute("SAVEPOINT punto_seguro_empleado") 
        print("   [2/4] SAVEPOINT 'punto_seguro_empleado' creado.")

        # PASO 3: Intentar insertar Gasto (Pedimos datos)
        print("\n   --- Ahora vamos a insertar el gasto ---")
        print("   (Truco: Introduce letras en el IMPORTE para forzar un error y ver el rollback)")
        
        destinatario = input("   Destinatario: ")
        concepto = input("   Concepto gasto: ")
        importe_str = input("   Importe (pon letras para fallar, números para éxito): ")

        # Intentamos convertir
        importe = float(importe_str) 

        # Insertamos Gasto
        out_id = cur.var(int)
        cur.execute("""INSERT INTO Gasto (Destinatario, Concepto, Importe) 
                       VALUES (:1, :2, :3) RETURNING CodGasto INTO :4""",
                    [destinatario, concepto, importe, out_id])
        
        valores_devueltos = out_id.getvalue()
        if valores_devueltos:
            cod_gasto = int(valores_devueltos[0])
        else:
            raise Exception("No se generó ningún ID de gasto.")
        
        # Asignamos gasto a empleado (Tabla Cobra)
        cur.execute("INSERT INTO Cobra (CodGasto, DNIEmpleado) VALUES (:1, :2)", 
                    [cod_gasto, dni])
        
        print(f"   [3/4] Gasto insertado correctamente ID: {cod_gasto}")

        # PASO 4: COMMIT FINAL
        cn.commit()
        print("   [4/4] TODO CORRECTO. Commit realizado.")

    except ValueError:
        print("\n   ERROR DETECTADO! Has introducido un importe inválido.")
        _gestionar_error_savepoint(cn, cur, empleado_nuevo, dni)
        
    except oracledb.Error as e:
        print(f"\n   ERROR DE ORACLE: {e}")
        _gestionar_error_savepoint(cn, cur, empleado_nuevo, dni)
        
    finally:
        cur.close()

def _gestionar_error_savepoint(cn, cur, empleado_nuevo, dni):
    """Lógica de recuperación usando ROLLBACK TO"""
    if empleado_nuevo:
        print("   Activando protocolo de recuperación...")
        cur.execute("ROLLBACK TO SAVEPOINT punto_seguro_empleado")
        
        print(f"   RECUPERACION COMPLETADA: El Gasto se canceló,")
        print("      (Has usado ROLLBACK TO SAVEPOINT con éxito)")
    else:
        cn.rollback()
        print("   Operación cancelada completamente.")


# ========= MAIN =========
def main():
    cn = get_conn()
    print(f"DEMOSTRACION SEMINARIO 1 - Usuario: {USER}")
    
    while True:
        print("\n" + "="*50)
        print("1. Borrar Ingreso (Prueba ROLLBACK estándar)")
        print("2. Registrar Gasto (Prueba SAVEPOINT)")
        print("3. Borrar Gasto")
        print("4. Ver Ingresos")
        print("5. Ver Gastos")
        print("6. Salir")
        print("="*50)
        
        op = input("Elige opción: ")
        
        if op == "1": borrar_ingreso_demo_rollback(cn)
        elif op == "2": registrar_gasto_con_savepoint_explicado(cn)
        elif op == "3": borrar_gasto(cn)
        elif op == "4": listar_ingresos(cn)
        elif op == "5": listar_gastos(cn)
        elif op == "6": 
            cn.close()
            break

if __name__ == "__main__":
    main()