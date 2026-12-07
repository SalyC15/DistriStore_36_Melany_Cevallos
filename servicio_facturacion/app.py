# =========================================================
# Servicio de FACTURACIÓN (SOAP) - puerto 5004
# La factura se arma igual que en la práctica de la Unidad 4
# (validar_datos, crear_factura_xml, formatear_xml).
# Encima solo se agrega lo mínimo de SOAP: el WSDL y el sobre (Envelope).
# =========================================================
import os
import xml.etree.ElementTree as ET
from xml.dom import minidom

from dotenv import load_dotenv
from flask import Flask, request, Response

load_dotenv()

app = Flask(__name__)

IVA_PORCENTAJE = 0.15
NS_SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
PUERTO = int(os.getenv("PUERTO", 5004))


# ---------- Igual que en la diapositiva ----------
def validar_datos(datos):
    errores = []
    if not datos.get("numero"):
        errores.append("El número de factura es obligatorio.")
    if not datos.get("fecha"):
        errores.append("La fecha es obligatoria.")
    cliente = datos.get("cliente", {})
    for campo in ["nombre", "cedula_ruc", "correo", "direccion"]:
        if not cliente.get(campo):
            errores.append(f"El campo cliente.{campo} es obligatorio.")
    if not datos.get("productos"):
        errores.append("Debe existir al menos un producto.")
    for p in datos.get("productos", []):
        if float(p["cantidad"]) <= 0 or float(p["precio_unitario"]) <= 0:
            errores.append(f"Cantidad y precio de {p['nombre']} deben ser mayores a 0.")
    return errores


def formatear_xml(elemento):
    xml_sin_formato = ET.tostring(elemento, encoding="utf-8")
    return minidom.parseString(xml_sin_formato).toprettyxml(indent="    ")


def crear_factura_xml(datos):
    factura = ET.Element("Factura")

    cabecera = ET.SubElement(factura, "Cabecera")
    ET.SubElement(cabecera, "Numero").text = datos["numero"]
    ET.SubElement(cabecera, "Fecha").text = datos["fecha"]

    cliente = ET.SubElement(factura, "Cliente")
    ET.SubElement(cliente, "Nombre").text = datos["cliente"]["nombre"]
    ET.SubElement(cliente, "CedulaRUC").text = datos["cliente"]["cedula_ruc"]
    ET.SubElement(cliente, "Correo").text = datos["cliente"]["correo"]
    ET.SubElement(cliente, "Direccion").text = datos["cliente"]["direccion"]

    detalle = ET.SubElement(factura, "Detalle")
    subtotal_general = 0
    for item in datos["productos"]:
        cantidad = float(item["cantidad"])
        precio_unitario = float(item["precio_unitario"])
        subtotal_producto = cantidad * precio_unitario
        subtotal_general += subtotal_producto
        producto = ET.SubElement(detalle, "Producto")
        ET.SubElement(producto, "Nombre").text = item["nombre"]
        ET.SubElement(producto, "Cantidad").text = str(item["cantidad"])
        ET.SubElement(producto, "PrecioUnitario").text = f"{precio_unitario:.2f}"
        ET.SubElement(producto, "Subtotal").text = f"{subtotal_producto:.2f}"

    iva = subtotal_general * IVA_PORCENTAJE
    total = subtotal_general + iva
    totales = ET.SubElement(factura, "Totales")
    ET.SubElement(totales, "Subtotal").text = f"{subtotal_general:.2f}"
    ET.SubElement(totales, "IVA").text = f"{iva:.2f}"
    ET.SubElement(totales, "Total").text = f"{total:.2f}"
    ET.SubElement(factura, "Estado").text = "Generada"
    return formatear_xml(factura)


# ---------- Lo mínimo de SOAP ----------
def sobre_soap(contenido_xml, codigo=200):
    """Mete la respuesta dentro de <soap:Envelope><soap:Body> ... </soap:Body></soap:Envelope>."""
    contenido_xml = contenido_xml.replace('<?xml version="1.0" ?>', "")
    xml = (f'<soap:Envelope xmlns:soap="{NS_SOAP}"><soap:Body>'
           f'{contenido_xml}</soap:Body></soap:Envelope>')
    return Response(xml, status=codigo, mimetype="text/xml")


@app.route("/soap", methods=["GET"])
def wsdl():
    # El contrato del servicio (WSDL) está en el archivo factura.wsdl
    with open(os.path.join(os.path.dirname(__file__), "factura.wsdl"), encoding="utf-8") as f:
        return Response(f.read().replace("PUERTO", str(PUERTO)), mimetype="text/xml")


@app.route("/soap", methods=["POST"])
def generar_factura():
    # 1. Leer los datos del mensaje SOAP y pasarlos a un diccionario (como el JSON de la diapositiva)
    try:
        peticion = ET.fromstring(request.data).find(f"{{{NS_SOAP}}}Body/GenerarFactura")
        datos = {
            "numero": peticion.findtext("numero"),
            "fecha": peticion.findtext("fecha"),
            "cliente": {c.tag: c.text for c in peticion.find("cliente")},
            "productos": [{c.tag: c.text for c in p} for p in peticion.findall("productos/producto")],
        }
        errores = validar_datos(datos)
    except Exception:
        errores = ["El mensaje SOAP no tiene el formato esperado."]

    # 2. Si hay errores se responde un SOAP Fault
    if errores:
        fault = f"<soap:Fault><faultcode>soap:Client</faultcode><faultstring>{' '.join(errores)}</faultstring></soap:Fault>"
        return sobre_soap(fault, 500)

    # 3. Si todo está bien se responde la factura XML dentro del sobre SOAP
    return sobre_soap(f"<GenerarFacturaResponse>{crear_factura_xml(datos)}</GenerarFacturaResponse>")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PUERTO)
