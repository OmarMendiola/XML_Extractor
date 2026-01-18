import csv
import glob
import os
import xml.etree.ElementTree as ET
import tkinter as tk
from tkinter import filedialog

# --- CATALOGO DE REGIMENES FISCALES (Fuente: SAT) ---
CATALOGO_REGIMENES = {
    '601': 'General de Ley Personas Morales',
    '603': 'Personas Morales con Fines no Lucrativos',
    '605': 'Sueldos y Salarios e Ingresos Asimilados a Salarios',
    '606': 'Arrendamiento',
    '607': 'Régimen de Enajenación o Adquisición de Bienes',
    '608': 'Demás ingresos',
    '610': 'Residentes en el Extranjero sin Establecimiento Permanente en México',
    '611': 'Ingresos por Dividendos (socios y accionistas)',
    '612': 'Personas Físicas con Actividades Empresariales y Profesionales',
    '614': 'Ingresos por intereses',
    '615': 'Régimen de los ingresos por obtención de premios',
    '616': 'Sin obligaciones fiscales',
    '620': 'Sociedades Cooperativas de Producción que optan por diferir sus ingresos',
    '621': 'Incorporación Fiscal',
    '622': 'Actividades Agrícolas, Ganaderas, Silvícolas y Pesqueras',
    '623': 'Opcional para Grupos de Sociedades',
    '624': 'Coordinados',
    '625': 'Régimen de las Actividades Empresariales con ingresos a través de Plataformas Tecnológicas',
    '626': 'Régimen Simplificado de Confianza'
}

def obtener_datos_cfdi(archivo_xml):
    """
    Parsea un archivo XML de CFDI 4.0 y devuelve un diccionario con los datos clave.
    Incluye la descripción del régimen fiscal en lugar de solo la clave.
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

        # --- EXTRACCIÓN Y MAPEO DE REGIMENES ---
        # Emisor (Quien expide)
        clave_regimen_emisor = emisor.get('RegimenFiscal', '') if emisor is not None else ''
        nombre_regimen_emisor = CATALOGO_REGIMENES.get(clave_regimen_emisor, clave_regimen_emisor)

        # Receptor (Quien recibe la factura)
        # En CFDI 4.0 el atributo es "RegimenFiscalReceptor"
        clave_regimen_receptor = receptor.get('RegimenFiscalReceptor', '') if receptor is not None else ''
        nombre_regimen_receptor = CATALOGO_REGIMENES.get(clave_regimen_receptor, clave_regimen_receptor)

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
                # Buscamos el primer pago registrado para datos generales
                primer_pago = pagos_node.find('pago20:Pago', ns)
                if primer_pago is not None:
                    forma_pago = primer_pago.get('FormaDePagoP', '')
                    moneda = primer_pago.get('MonedaP', '')
                    total = primer_pago.get('Monto', '0.00')
                    metodo_pago = "N/A (Pago)"
                    descripcion = "Pago recibido (REP)"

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
            'Regimen Emisor': nombre_regimen_emisor,  # <--- NUEVO CAMPO
            'RFC Receptor': receptor.get('Rfc', '') if receptor is not None else '',
            'Nombre Receptor': receptor.get('Nombre', '') if receptor is not None else '',
            'Regimen Receptor': nombre_regimen_receptor, # <--- NUEVO CAMPO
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

    # 2. Definir las columnas del CSV (Se agregaron Regimen Emisor y Receptor)
    columnas = [
        'Archivo', 'UUID', 'Fecha',
        'RFC Emisor', 'Nombre Emisor', 'Regimen Emisor',
        'RFC Receptor', 'Nombre Receptor', 'Regimen Receptor',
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
                    # Filtrar solo las columnas definidas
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