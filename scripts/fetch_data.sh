#!/bin/sh
# Download the source files into data/. About 65 MB. They are not stored in this repository.
set -e
cd "$(dirname "$0")/../data"
get() { # repository, folder
  [ -d "$2" ] || git clone --depth 1 --filter=blob:none --no-checkout -q "https://github.com/$1" "$2"
}
get youshengCode/IfcSampleFiles duplex
git -C duplex checkout -q HEAD -- Ifc2x3_Duplex_Architecture.ifc Ifc2x3_Duplex_Mechanical.ifc \
  Ifc2x3_Duplex_Plumbing.ifc Ifc2s3_Duplex_Electrical.ifc
get buildingsmart-community/Community-Sample-Test-Files site
S="IFC 2.3.0.1 (IFC 2x3)/Schependomlaan"
git -C site checkout -q HEAD -- "$S/Planning/XML" "$S/Event log/Eventlog with As Built information" "$S/README.md"
cp "site/$S/Planning/XML/"*.xml plan.xml
cp "site/$S/Event log/Eventlog with As Built information/"*.csv site-log.csv
echo "Ready: $(ls | tr '\n' ' ')"
