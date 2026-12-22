#!/bin/sh
# Builds everything and puts the downloads in out/. Leaves out a version whose tools are not installed.
set -e
cd "$(dirname "$0")"
rm -rf out && mkdir out
[ -d node_modules ] || npm ci
npm run -s build

if command -v dotnet >/dev/null; then
  dotnet build -c Release -v q -nologo windows
  cp -r windows/bin/Release/net48 "out/OK Picker"
  cp LICENSE "out/OK Picker/LICENSE.txt" && cp THIRD-PARTY.md "out/OK Picker/THIRD-PARTY.txt"
  powershell -NoProfile -Command "Compress-Archive -Force 'out/OK Picker' out/OK-Picker-Clip-Studio-Windows.zip"
  rm -r "out/OK Picker"
else echo "no .NET SDK: Windows version left out"; fi

if [ -n "$ANDROID_HOME" ]; then
  (cd android && ./gradlew -q assembleRelease)
  cp android/app/build/outputs/apk/release/app-release*.apk out/OK-Picker-Clip-Studio-Android.apk
else echo "ANDROID_HOME not set: Android version left out"; fi

node photoshop/pack.mjs
cp photoshop/dist/ok_picker.ccx out/OK-Picker-Photoshop.ccx

python krita/pack.py
cp krita/dist/ok_picker.zip out/OK-Picker-Krita.zip
ls -l out
