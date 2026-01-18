import csv
import glob
import os
import xml.etree.ElementTree as ET
import tkinter as tk
from tkinter import filedialog


def obtener_datos_cfdi(archivo_xml):
    """
    Parsea un archivo XML de CFDI 4.0 y devuelve un diccionario con los datos clave.
    Soporta Facturas (I) y Complementos de Pago (P).
    Corregido para evitar DeprecationWarning en Python 3.12+.
    """
    try:
        tree = ET.parse(archivo_xml)
        root = tree.getroot()

        # Definir los namespaces del SAT
        ns = {
            'cfdi': 'http://www.sat.gob.mx/cfd/4',
            'tfd': 'http://www.sat.gob.mx/TimbreFiscalDigital',
            'pago20': 'http://www.sat.gob.mx/Pagos20'
        }

        # Nodos principales
        complemento = root.find('cfdi:Complemento', ns)
        tfd = complemento.find('tfd:TimbreFiscalDigital', ns) if complemento is not None else None
        emisor = root.find('cfdi:Emisor', ns)
        receptor = root.find('cfdi:Receptor', ns)

        # Datos generales
        tipo_comprobante = root.get('TipoDeComprobante', '')
        metodo_pago = root.get('MetodoPago', '')
        forma_pago = root.get('FormaPago', '')
        total = root.get('Total', '0.00')
        subtotal = root.get('SubTotal', '0.00')
        moneda = root.get('Moneda', '')
        descuento = root.get('Descuento', '0.00')
        descripcion = ''

        # Variable para acumular IVA
        iva_total = 0.0

        # --- LÓGICA ESPECIAL PARA COMPLEMENTOS DE PAGO (REP) ---
        if tipo_comprobante == 'P':
            pagos_node = complemento.find('pago20:Pagos', ns) if complemento is not None else None
            if pagos_node is not None:
                # Buscamos el primer pago registrado
                primer_pago = pagos_node.find('pago20:Pago', ns)
                if primer_pago is not None:
                    forma_pago = primer_pago.get('FormaDePagoP', '')
                    moneda = primer_pago.get('MonedaP', '')
                    total = primer_pago.get('Monto', '0.00')
                    metodo_pago = "N/A (Pago)"
                    descripcion = "Pago recibido (REP)"

                    # CORRECCIÓN DE WARNINGS AQUÍ:
                    # Usamos 'is not None' en lugar de evaluar el objeto directamente
                    impuestos_p = primer_pago.find('pago20:ImpuestosP', ns)
                    if impuestos_p is not None:
                        traslados_p = impuestos_p.find('pago20:TrasladosP', ns)
                        if traslados_p is not None:
                            for t in traslados_p.findall('pago20:TrasladoP', ns):
                                if t.get('ImpuestoP') == '002':  # 002 es IVA
                                    try:
                                        iva_total += float(t.get('ImporteP', '0'))
                                    except ValueError:
                                        pass

        else:
            # --- LÓGICA PARA FACTURAS DE INGRESO / EGRESO ---
            conceptos = root.find('cfdi:Conceptos', ns)
            primer_concepto = conceptos.find('cfdi:Concepto', ns) if conceptos is not None else None
            descripcion = primer_concepto.get('Descripcion', '') if primer_concepto is not None else ''

            # Calcular IVA buscando en los impuestos globales
            impuestos = root.find('cfdi:Impuestos', ns)
            if impuestos is not None:
                traslados = impuestos.find('cfdi:Traslados', ns)
                if traslados is not None:
                    for t in traslados.findall('cfdi:Traslado', ns):
                        if t.get('Impuesto') == '002':  # 002 es IVA
                            try:
                                iva_total += float(t.get('Importe', '0'))
                            except ValueError:
                                pass

        # Construir el diccionario de datos
        datos = {
            'Archivo': os.path.basename(archivo_xml),
            'UUID': tfd.get('UUID') if tfd is not None else 'No encontrado',
            'Fecha': root.get('Fecha', ''),
            'RFC Emisor': emisor.get('Rfc', '') if emisor is not None else '',
            'Nombre Emisor': emisor.get('Nombre', '') if emisor is not None else '',
            'RFC Receptor': receptor.get('Rfc', '') if receptor is not None else '',
            'Nombre Receptor': receptor.get('Nombre', '') if receptor is not None else '',
            'Uso CFDI': receptor.get('UsoCFDI', '') if receptor is not None else '',
            'Descripcion (1er Concepto)': descripcion,
            'Moneda': moneda,
            'Tipo de Comprobante': tipo_comprobante,
            'SubTotal': subtotal,
            'Descuento': descuento,
            'IVA Total': f"{iva_total:.2f}",
            'Total': total,
            'Serie': root.get('Serie', ''),
            'Folio': root.get('Folio', ''),
            'Fecha Timbrado': tfd.get('FechaTimbrado', '') if tfd is not None else '',
            'Metodo Pago': metodo_pago,
            'Forma de pago': forma_pago
        }
        return datos

    except ET.ParseError:
        print(f"Error: No se pudo leer el archivo {archivo_xml}. Formato XML inválido.")
        return None
    except Exception as e:
        print(f"Error procesando {archivo_xml}: {e}")
        return None


def seleccionar_carpeta_grafica():
    """Abre una ventana para que el usuario seleccione la carpeta"""
    print("Abriendo ventana de selección de carpeta...")
    root = tk.Tk()
    root.withdraw()
    carpeta = filedialog.askdirectory(title="Selecciona la carpeta que contiene los XML")
    root.destroy()
    return carpeta


def main():
    # 1. Seleccionar carpeta
    carpeta_seleccionada = seleccionar_carpeta_grafica()

    if not carpeta_seleccionada:
        print("No seleccionaste ninguna carpeta. El programa se detendrá.")
        return

    print(f"Carpeta seleccionada: {carpeta_seleccionada}")

    # Construir la ruta de búsqueda
    ruta_busqueda = os.path.join(carpeta_seleccionada, "*.xml")
    archivos_xml = glob.glob(ruta_busqueda)

    if not archivos_xml:
        print("No se encontraron archivos .xml en la carpeta seleccionada.")
        return

    print(f"Se encontraron {len(archivos_xml)} archivos. Procesando...")

    # 2. Definir las columnas del CSV
    columnas = [
        'Archivo', 'UUID', 'Fecha',
        'RFC Emisor', 'Nombre Emisor',
        'RFC Receptor', 'Nombre Receptor',
        'Uso CFDI', 'Descripcion (1er Concepto)',
        'SubTotal', 'Descuento', 'IVA Total', 'Total', 'Moneda',
        'Serie', 'Folio', 'Tipo de Comprobante',
        'Fecha Timbrado', 'Metodo Pago', 'Forma de pago'
    ]

    # 3. Crear y escribir el archivo CSV
    nombre_csv = os.path.join(carpeta_seleccionada, 'resumen_facturas_detallado.csv')

    try:
        with open(nombre_csv, mode='w', newline='', encoding='utf-8-sig') as archivo_csv:
            writer = csv.DictWriter(archivo_csv, fieldnames=columnas)
            writer.writeheader()

            contador = 0
            for xml_file in archivos_xml:
                datos = obtener_datos_cfdi(xml_file)
                if datos:
                    datos_filtrados = {k: v for k, v in datos.items() if k in columnas}
                    writer.writerow(datos_filtrados)
                    contador += 1

        print(f"----------------------------------------------------")
        print(f"Proceso finalizado.")
        print(f"Se procesaron {contador} facturas.")
        print(f"Archivo guardado en: {nombre_csv}")

    except IOError:
        print(f"Error: No se pudo escribir el archivo CSV. Verifica que no esté abierto en Excel.")


if __name__ == "__main__":
    main()