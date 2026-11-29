import os
import sys
from pathlib import Path

gisbase = os.environ.get("GISBASE") or r"C:\Program Files\QGIS 3.44.15\apps\grass\grass85"
for d in [os.path.join(gisbase, "bin"), os.path.join(gisbase, "lib"), os.path.join(gisbase, "extrabin"), r"C:\Program Files\QGIS 3.44.15\bin"]:
    if os.path.exists(d) and d not in os.environ.get("PATH", ""):
        os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")

import grass.script as gs

source, output = map(Path, sys.argv[1:])
gs.run_command("r.in.gdal", input=str(source), output="elevation", overwrite=True)
gs.run_command("g.region", raster="elevation")
gs.run_command("r.watershed", elevation="elevation", accumulation="flow", tci="wetness", overwrite=True)
for name in ("flow", "wetness"):
    gs.run_command("r.out.gdal", input=name, output=str(output / (name + ".tif")),
                   type="Float32", nodata=-9999, flags="f", overwrite=True)

