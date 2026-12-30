from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
from io import BytesIO
from utils.time_utils import app_now

def generar_pdf_reporte(accesos, tipo_reporte, fecha_inicio, fecha_fin, titulo="Reporte de Accesos"):
    """Generar PDF del reporte de accesos"""
    
    # Crear buffer para el PDF
    buffer = BytesIO()
    
    # Crear documento
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=30)
    
    # Lista de elementos del PDF
    elements = []
    
    # Estilos
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=16,
        spaceAfter=30,
        alignment=1  # Centrado
    )
    
    # Título
    title = Paragraph(titulo, title_style)
    elements.append(title)
    
    # Información del reporte
    info_text = f"""
    <b>Tipo de Reporte:</b> {tipo_reporte.capitalize()}<br/>
    <b>Período:</b> {fecha_inicio} {f' al {fecha_fin}' if tipo_reporte == 'mensual' else ''}<br/>
    <b>Generado el:</b> {app_now().strftime('%Y-%m-%d %I:%M %p')}<br/>
    <b>Total de registros:</b> {len(accesos)}
    """
    
    info_paragraph = Paragraph(info_text, styles['Normal'])
    elements.append(info_paragraph)
    elements.append(Spacer(1, 20))
    
    # Tabla de datos
    if accesos:
        # Encabezados de la tabla
        data = [['Fecha/Hora', 'Visitante', 'Tipo', 'Autorizado', 'Guardia']]
        
        # Datos
        for acceso in accesos:
            fecha_str = acceso['fecha_hora'].strftime('%Y-%m-%d %I:%M %p')
            visitante = acceso.get('visitante', 'N/A')
            tipo = acceso['tipo'].capitalize()
            autorizado = 'Sí' if acceso['autorizado'] else 'No'
            guardia = acceso.get('guardia', 'Sistema')
            
            data.append([fecha_str, visitante, tipo, autorizado, guardia])
        
        # Crear tabla
        table = Table(data, colWidths=[1.5*inch, 2*inch, 0.8*inch, 0.8*inch, 1.5*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        
        elements.append(table)
    else:
        no_data = Paragraph("<b>No hay registros para el período seleccionado</b>", styles['Normal'])
        elements.append(no_data)
    
    # Generar PDF
    doc.build(elements)
    
    # Obtener contenido del buffer
    pdf = buffer.getvalue()
    buffer.close()
    
    return pdf
