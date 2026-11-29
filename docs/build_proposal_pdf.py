"""
Compile GIS_Project_Proposal_Project2.pdf strictly on 1 single A4 page
with clean, monochrome typography and no footers, matching GIS_Project_Proposal_Project2.tex.
"""
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
import pypdf

root = Path(__file__).resolve().parent
pdf_path = str(root / "GIS_Project_Proposal_Project2.pdf")

def build_proposal_pdf():
    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=A4,
        leftMargin=34,
        rightMargin=34,
        topMargin=26,
        bottomMargin=26
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'PTitle',
        parent=styles['Heading1'],
        fontName='Times-Bold',
        fontSize=12.5,
        leading=14.5,
        alignment=1,
        textColor=colors.black,
        spaceAfter=3
    )

    h1_style = ParagraphStyle(
        'PH1',
        parent=styles['Normal'],
        fontName='Times-Bold',
        fontSize=8.5,
        leading=10.2,
        textColor=colors.black,
        spaceBefore=3,
        spaceAfter=1
    )

    body_style = ParagraphStyle(
        'PBody',
        parent=styles['Normal'],
        fontName='Times-Roman',
        fontSize=7.8,
        leading=9.4,
        textColor=colors.black,
        alignment=4,
        spaceAfter=1.5
    )

    bullet_style = ParagraphStyle(
        'PBullet',
        parent=styles['Normal'],
        fontName='Times-Roman',
        fontSize=7.5,
        leading=9.0,
        textColor=colors.black,
        leftIndent=12,
        spaceAfter=1
    )

    story = []

    story.append(Paragraph("PROJECT PROPOSAL: GEOGRAPHIC INFORMATION SYSTEM", title_style))
    story.append(HRFlowable(width="100%", thickness=0.8, color=colors.black, spaceBefore=1, spaceAfter=3))

    story.append(Paragraph("<b>1.) Title of the Project:</b>", h1_style))
    story.append(Paragraph("Multi-Criteria Flood Susceptibility Zonation and Inundation Extent Mapping Using AHP, Sentinel-1 SAR, and QGIS: A Case Study of Lower Yamuna River Basin", body_style))

    story.append(Paragraph("<b>2.) Group Members with Roll Numbers:</b>", h1_style))
    members_data = [
        [Paragraph("&bull; <b>Hemant Jagnani</b> (Roll No: BT2024226)", body_style), Paragraph("&bull; <b>Ayush Patel</b> (Roll No: BT2024171)", body_style)],
        [Paragraph("&bull; <b>Vraj Vashi</b> (Roll No: BT2024062)", body_style), Paragraph("&bull; <b>Aangir Doshi</b> (Roll No: BT2024078)", body_style)]
    ]
    t_members = Table(members_data, colWidths=[260, 260])
    t_members.setStyle(TableStyle([('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('BOTTOMPADDING', (0,0), (-1,-1), 0), ('TOPPADDING', (0,0), (-1,-1), 0)]))
    story.append(t_members)

    story.append(Paragraph("<b>3.) Background of the Problem:</b>", h1_style))
    story.append(Paragraph("Recurrent fluvial flooding along the Yamuna River corridor, intensified by extreme precipitation anomalies and transboundary catchment releases, poses severe hazards to vulnerable habitations, agricultural tracts, and urban infrastructure. In July 2023, the Yamuna breached historic 45-year flood marks, submerging critical arterial roads and residential clusters. Data-driven flood management requires high-resolution spatial vulnerability mapping to optimize disaster preparedness, structural defenses, and municipal zoning.", body_style))

    story.append(Paragraph("<b>4.) Problem Statement:</b>", h1_style))
    story.append(Paragraph("Conventional 1D/2D hydraulic numerical simulations (e.g., HEC-RAS) require high-density river bathymetry, streamflow gauging cross-sections, and commercial licenses, making rapid regional assessments challenging. A transparent, reproducible multi-criteria spatial decision framework in open-source GIS is required to model catchment flood susceptibility, coupled with all-weather satellite Synthetic Aperture Radar (SAR) validation to empirically verify inundated floodplains.", body_style))

    story.append(Paragraph("<b>5.) Objective(s):</b>", h1_style))
    story.append(Paragraph("1. Extract morphometric and hydrological terrain parameters (slope, elevation, TWI, flow accumulation, drainage density) from satellite DEM using QGIS.", bullet_style))
    story.append(Paragraph("2. Construct an Analytic Hierarchy Process (AHP) weighted overlay model to classify the Lower Yamuna Basin into 5 flood susceptibility tiers (Very Low to Very High).", bullet_style))
    story.append(Paragraph("3. Delineate actual flood inundation extent from Sentinel-1 SAR imagery during the July 2023 flood event and statistically validate model accuracy using ROC-AUC metrics.", bullet_style))

    story.append(Paragraph("<b>6.) Research Questions:</b>", h1_style))
    story.append(Paragraph("1. Which geo-environmental factors (elevation, slope, TWI, distance to river, LULC) dominate flood vulnerability in the Lower Yamuna Basin?", bullet_style))
    story.append(Paragraph("2. To what degree of spatial accuracy do the AHP-derived susceptibility zones align with July 2023 Sentinel-1 radar-observed flood extent?", bullet_style))
    story.append(Paragraph("3. What proportion of settlements, road corridors, and farmland falls within high-risk flood zones?", bullet_style))

    story.append(Paragraph("<b>7.) Possible Datasets to be Used:</b>", h1_style))
    story.append(Paragraph("&bull; <b>Digital Elevation Model:</b> Copernicus GLO-30 / ALOS PALSAR radiometrically terrain-corrected DEM (OpenTopography / ASF DAAC).", bullet_style))
    story.append(Paragraph("&bull; <b>Satellite Radar Imagery:</b> Dual-polarization (VV/VH) Sentinel-1 C-band SAR GRD scenes for pre-flood and peak-flood stages.", bullet_style))
    story.append(Paragraph("&bull; <b>Ancillary Spatial Data:</b> HydroSHEDS continental stream networks; ESA WorldCover 10m LULC; OpenStreetMap transport vectors.", bullet_style))

    story.append(Paragraph("<b>8.) Possible Methods to be Adopted:</b>", h1_style))
    story.append(Paragraph("&bull; <b>Hydrological & Terrain Modeling:</b> Compute Topographic Wetness Index (TWI), river-relative height normalization, and regional drainage density.", bullet_style))
    story.append(Paragraph("&bull; <b>Multi-Criteria Decision Analysis (AHP):</b> Pairwise comparison matrix formulation, consistency ratio verification (CR &lt; 0.10), and map algebra weighted overlay.", bullet_style))
    story.append(Paragraph("&bull; <b>SAR Inundation Extraction:</b> Radiometric calibration and backscatter coefficient (&sigma;&deg;) thresholding on multi-temporal Sentinel-1 scenes.", bullet_style))
    story.append(Paragraph("&bull; <b>Statistical Validation:</b> Receiver Operating Characteristic (ROC) curve and Area Under the Curve (AUC) evaluation.", bullet_style))

    story.append(Paragraph("<b>9.) Expected Results:</b>", h1_style))
    story.append(Paragraph("A validated high-resolution Flood Susceptibility Map categorized from Very Low to Very High hazard tiers, an extracted flood footprint establishing model validity (AUC &gt; 0.85), and vulnerability exposure statistics detailing flood-impacted road networks, built-up clusters, and agricultural parcels.", body_style))

    story.append(Paragraph("<b>10.) Keywords:</b>", h1_style))
    story.append(Paragraph("Flood Susceptibility Mapping; Analytic Hierarchy Process (AHP); Sentinel-1 SAR; QGIS; Topographic Wetness Index (TWI); Lower Yamuna Basin.", body_style))

    story.append(Spacer(1, 2))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.black, spaceBefore=1, spaceAfter=2))
    story.append(Paragraph("<b>Referred Research Papers (from Listed Journals / Conferences):</b>", h1_style))
    refs = [
        "[1] Cabrera, J. S., & Lee, H. S. (2020). 'Flood susceptibility mapping in GIS using AHP and multi-parametric factors.' <i>Remote Sensing (MDPI)</i>, 12(4), 589.",
        "[2] Cian, F., Marconcini, M., & Ceccato, P. (2018). 'Normalized Difference Flood Index for rapid flood mapping using Sentinel-1 SAR.' <i>Remote Sensing of Environment</i>, 209, 214–229.",
        "[3] Wang, Y., & Li, Z. (2023). 'Impact of LULC on Urban Flooding Using AHP and Radar Remote Sensing.' <i>IEEE JSTARS</i>, 16, 4210–4222.",
        "[4] <i>IEEE IGARSS Proceedings</i> (2022). 'Synergistic use of Sentinel-1 SAR and Sentinel-2 MSI for near-real-time flood mapping.'"
    ]
    for r in refs:
        story.append(Paragraph(r, ParagraphStyle('PRef', parent=body_style, fontSize=6.8, leading=8.2, spaceAfter=1)))

    doc.build(story)
    reader = pypdf.PdfReader(pdf_path)
    print(f"Proposal PDF compiled successfully! Total pages: {len(reader.pages)}")

if __name__ == '__main__':
    build_proposal_pdf()
