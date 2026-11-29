<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis styleCategories="AllStyleCategories" version="3.44.15">
  <pipe>
    <rasterrenderer opacity="0.85" alphaBand="-1" band="1" type="paletted">
      <rasterTransparency/>
      <colorPalette>
        <paletteEntry value="1" color="#00bcd4" alpha="255" label="True Positive (Hit: Flooding Correctly Predicted)"/>
        <paletteEntry value="2" color="#e0e0e0" alpha="150" label="True Negative (Correct Rejection: Dry Ground)"/>
        <paletteEntry value="3" color="#ff9800" alpha="220" label="False Positive (False Alarm: Overpredicted Hazard)"/>
        <paletteEntry value="4" color="#e91e63" alpha="255" label="False Negative (Miss: Underpredicted Flood Inundation)"/>
      </colorPalette>
    </rasterrenderer>
    <brightnesscontrast brightness="0" contrast="0" gamma="1"/>
  </pipe>
  <blendMode>0</blendMode>
</qgis>
