# =========================================================
# Servicio de FACTURACIÓN (SOAP) - Puerto 5004
#   GET  /soap?wsdl  -> contrato WSDL
#   POST /soap       -> operación GenerarFactura (sobre SOAP en XML)
# =========================================================
import os
import xml.etree.ElementTree as ET
from datetime import datetime
from xml.dom import minidom

from dotenv import load_dotenv
from flask import Flask, request, Response

load_dotenv()

app = Flask(__name__)

IVA_PORCENTAJE = 0.15
NS_SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
NS_FAC = "http://distristore.com/facturacion"
PUERTO = int(os.getenv("PUERTO", 5004))

WSDL = f"""<?xml version="1.0" encoding="UTF-8"?>
<definitions name="FacturacionService"
    targetNamespace="{NS_FAC}"
    xmlns:tns="{NS_FAC}"
    xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"
    xmlns:xsd="http://www.w3.org/2001/XMLSchema"
    xmlns="http://schemas.xmlsoap.org/wsdl/">

  <types>
    <xsd:schema targetNamespace="{NS_FAC}" elementFormDefault="qualified">
      <xsd:complexType name="Producto">
        <xsd:sequence>
          <xsd:element name="nombre" type="xsd:string"/>
          <xsd:element name="cantidad" type="xsd:int"/>
          <xsd:element name="precio" type="xsd:decimal"/>
        </xsd:sequence>
      </xsd:complexType>
      <xsd:element name="GenerarFactura">
        <xsd:complexType>
          <xsd:sequence>
            <xsd:element name="pedidoId" type="xsd:int"/>
            <xsd:element name="clienteNombre" type="xsd:string"/>
            <xsd:element name="clienteCedula" type="xsd:string"/>
            <xsd:element name="productos">
              <xsd:complexType>
                <xsd:sequence>
                  <xsd:element name="producto" type="tns:Producto" maxOccurs="unbounded"/>
                </xsd:sequence>
              </xsd:complexType>
            </xsd:element>
          </xsd:sequence>
        </xsd:complexType>
      </xsd:element>
      <xsd:element name="GenerarFacturaResponse">
        <xsd:complexType>
          <xsd:sequence>
            <xsd:element name="numero" type="xsd:string"/>
            <xsd:element name="subtotal" type="xsd:decimal"/>
            <xsd:element name="impuesto" type="xsd:decimal"/>
            <xsd:element name="total" type="xsd:decimal"/>
            <xsd:element name="xmlFactura" type="xsd:string"/>
          </xsd:sequence>
        </xsd:complexType>
      </xsd:element>
    </xsd:schema>
  </types>

  <message name="GenerarFacturaRequest">
    <part name="parameters" element="tns:GenerarFactura"/>
  </message>
  <message name="GenerarFacturaResponse">
    <part name="parameters" element="tns:GenerarFacturaResponse"/>
  </message>

  <portType name="FacturacionPortType">
    <operation name="GenerarFactura">
      <input message="tns:GenerarFacturaRequest"/>
      <output message="tns:GenerarFacturaResponse"/>
    </operation>
  </portType>

  <binding name="FacturacionBinding" type="tns:FacturacionPortType">
    <soap:binding style="document" transport="http://schemas.xmlsoap.org/soap/http"/>
    <operation name="GenerarFactura">
      <soap:operation soapAction="GenerarFactura"/>
      <input><soap:body use="literal"/></input>
      <output><soap:body use="literal"/></output>
    </operation>
  </binding>

  <service name="FacturacionService">
    <port name="FacturacionPort" binding="tns:FacturacionBinding">
      <soap:address location="http://127.0.0.1:{PUERTO}/soap"/>
    </port>
  </service>
</definitions>"""


def formatear_xml(elemento):
    texto = ET.tostring(elemento, encoding="utf-8")
    return minidom.parseString(texto).toprettyxml(indent="    ")


def crear_factura_xml(numero, cliente_nombre, cliente_cedula, productos):
    """Arma la factura en XML (igual que en la práctica de la Unidad 4)."""
    factura = ET.Element("Factura")
    cabecera = ET.SubElement(factura, "Cabecera")
    ET.SubElement(cabecera, "Numero").text = numero
    ET.SubElement(cabecera, "Fecha").text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cliente = ET.SubElement(factura, "Cliente")
    ET.SubElement(cliente, "Nombre").text = cliente_nombre
    ET.SubElement(cliente, "CedulaRUC").text = cliente_cedula

    detalle = ET.SubElement(factura, "Detalle")
    subtotal_general = 0
    for p in productos:
        subtotal = p["cantidad"] * p["precio"]
        subtotal_general += subtotal
        producto = ET.SubElement(detalle, "Producto")
        ET.SubElement(producto, "Nombre").text = p["nombre"]
        ET.SubElement(producto, "Cantidad").text = str(p["cantidad"])
        ET.SubElement(producto, "PrecioUnitario").text = f"{p['precio']:.2f}"
        ET.SubElement(producto, "Subtotal").text = f"{subtotal:.2f}"

    iva = round(subtotal_general * IVA_PORCENTAJE, 2)
    total = round(subtotal_general + iva, 2)
    totales = ET.SubElement(factura, "Totales")
    ET.SubElement(totales, "Subtotal").text = f"{subtotal_general:.2f}"
    ET.SubElement(totales, "IVA").text = f"{iva:.2f}"
    ET.SubElement(totales, "Total").text = f"{total:.2f}"
    ET.SubElement(factura, "Estado").text = "Generada"
    return round(subtotal_general, 2), iva, total, formatear_xml(factura)


def respuesta_soap(cuerpo, codigo=200):
    sobre = ET.Element(f"{{{NS_SOAP}}}Envelope")
    body = ET.SubElement(sobre, f"{{{NS_SOAP}}}Body")
    body.append(cuerpo)
    return Response(ET.tostring(sobre, encoding="unicode"), status=codigo,
                    mimetype="text/xml")


def soap_fault(mensaje):
    fault = ET.Element(f"{{{NS_SOAP}}}Fault")
    ET.SubElement(fault, "faultcode").text = "soap:Client"
    ET.SubElement(fault, "faultstring").text = mensaje
    return respuesta_soap(fault, 500)


@app.route("/soap", methods=["GET"])
def wsdl():
    return Response(WSDL, mimetype="text/xml")


@app.route("/soap", methods=["POST"])
def generar_factura():
    ns = {"soap": NS_SOAP, "fac": NS_FAC}
    try:
        raiz = ET.fromstring(request.data)
    except ET.ParseError:
        return soap_fault("El mensaje no es un XML válido")

    operacion = raiz.find("soap:Body/fac:GenerarFactura", ns)
    if operacion is None:
        return soap_fault("Operación no soportada")

    try:
        pedido_id = int(operacion.findtext("fac:pedidoId", namespaces=ns))
        cliente_nombre = operacion.findtext("fac:clienteNombre", namespaces=ns)
        cliente_cedula = operacion.findtext("fac:clienteCedula", namespaces=ns)
        productos = []
        for p in operacion.findall("fac:productos/fac:producto", ns):
            productos.append({
                "nombre": p.findtext("fac:nombre", namespaces=ns),
                "cantidad": int(p.findtext("fac:cantidad", namespaces=ns)),
                "precio": float(p.findtext("fac:precio", namespaces=ns)),
            })
    except (TypeError, ValueError):
        return soap_fault("Datos incompletos o con formato incorrecto")

    if not cliente_nombre or not cliente_cedula or not productos:
        return soap_fault("Cliente y productos son obligatorios")
    if any(p["cantidad"] <= 0 or p["precio"] <= 0 for p in productos):
        return soap_fault("Cantidades y precios deben ser mayores a 0")

    # El número depende del pedido -> un pedido siempre tiene el mismo número de factura
    numero = f"F001-{pedido_id:09d}"
    subtotal, iva, total, xml_factura = crear_factura_xml(numero, cliente_nombre, cliente_cedula, productos)

    respuesta = ET.Element(f"{{{NS_FAC}}}GenerarFacturaResponse")
    ET.SubElement(respuesta, f"{{{NS_FAC}}}numero").text = numero
    ET.SubElement(respuesta, f"{{{NS_FAC}}}subtotal").text = f"{subtotal:.2f}"
    ET.SubElement(respuesta, f"{{{NS_FAC}}}impuesto").text = f"{iva:.2f}"
    ET.SubElement(respuesta, f"{{{NS_FAC}}}total").text = f"{total:.2f}"
    ET.SubElement(respuesta, f"{{{NS_FAC}}}xmlFactura").text = xml_factura
    return respuesta_soap(respuesta)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PUERTO)
