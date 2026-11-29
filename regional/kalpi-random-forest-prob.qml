<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis styleCategories="AllStyleCategories" version="3.44.15">
  <pipe>
    <rasterrenderer opacity="0.85" alphaBand="-1" classificationMin="0" classificationMax="1" band="1" type="singlebandpseudocolor">
      <rasterTransparency/>
      <minMaxOrigin>
        <limits>None</limits>
        <extent>WholeRaster</extent>
        <statAccuracy>Estimated</statAccuracy>
        <cumulativeCutLower>0.02</cumulativeCutLower>
        <cumulativeCutUpper>0.98</cumulativeCutUpper>
        <stdDevFactor>2</stdDevFactor>
      </minMaxOrigin>
      <rastershader>
        <colorrampshader classificationMode="1" clip="0" colorRampType="INTERPOLATED" labelPrecision="2" minimumValue="0" maximumValue="1">
          <colorramp type="gradient" name="[source]">
            <Option type="Map">
              <Option value="26,150,65,255" name="color1" type="QString"/>
              <Option value="215,25,28,255" name="color2" type="QString"/>
              <Option value="0" name="discrete" type="QString"/>
              <Option value="gradient" name="rampType" type="QString"/>
              <Option value="0.2;166,217,106,255:0.4;255,255,191,255:0.6;253,174,97,255:0.8;215,25,28,255" name="stops" type="QString"/>
            </Option>
          </colorramp>
          <item value="0.00" label="Very Low Susceptibility (0.00 - 0.20)" alpha="255" color="#1a9641"/>
          <item value="0.20" label="Low Susceptibility (0.20 - 0.40)" alpha="255" color="#a6d96a"/>
          <item value="0.40" label="Moderate Susceptibility (0.40 - 0.60)" alpha="255" color="#ffffbf"/>
          <item value="0.60" label="High Susceptibility (0.60 - 0.80)" alpha="255" color="#fdae61"/>
          <item value="0.80" label="Very High Susceptibility (0.80 - 1.00)" alpha="255" color="#d7191c"/>
          <item value="1.00" label="Critical Inundation Core (1.00)" alpha="255" color="#99000d"/>
        </colorrampshader>
      </rastershader>
    </rasterrenderer>
    <brightnesscontrast brightness="0" contrast="0" gamma="1"/>
    <huesaturation colorizeGreen="128" colorizeRed="255" colorizeOn="0" grayscaleMode="0" colorizeStrength="100" colorizeBlue="128" saturation="0"/>
    <rasterresampler maxOversampling="2"/>
  </pipe>
  <blendMode>0</blendMode>
</qgis>
