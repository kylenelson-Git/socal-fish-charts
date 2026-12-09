#!/usr/bin/env bash
# Finishes the Xcode project that `npx cap add ios` creates, so nothing has to be clicked in Xcode:
# home-screen name, the permission messages iOS shows, icon, launch screen, iPhone-only, version and build number.
#   cd mobile && npm install && npx cap add ios && bash scripts/ios-setup.sh && npx cap sync ios
set -euo pipefail
shopt -s nullglob
cd "$(dirname "$0")/.."
APP=ios/App/App PL=ios/App/App/Info.plist PBX=ios/App/App.xcodeproj/project.pbxproj
[ -f "$PL" ] && [ -f "$PBX" ] || { echo "No Xcode project yet. Run: npx cap add ios"; exit 1; }

VER=$(grep -m1 -o "VERSION = '[0-9.]*'" ../web/app.js | grep -o '[0-9.]\+')
BUILD=${BUILD_NUMBER:-1}
echo "SoCal Bight $VER ($BUILD)"

set_str() { plutil -replace "$1" -string "$2" "$PL"; }
set_str CFBundleDisplayName "SoCal Bight"
set_str NSLocationWhenInUseUsageDescription "Shows where you are on the chart, records your fishing tracks and marks where you logged a catch. Your location stays on this iPhone unless you share it with a code group, and then it's encrypted so only your group can read it."
set_str NSLocationAlwaysAndWhenInUseUsageDescription "SoCal Bight only uses your location while you use the app: your spot on the chart, your tracks and where you logged a catch. It stays on this iPhone unless you share it with a code group, encrypted so only your group can read it."   # the location plugin can ask for "always", so App Store checks want this text too
set_str NSCameraUsageDescription "Take a photo of your catch for your log. Photos stay on this iPhone."
set_str NSPhotoLibraryUsageDescription "Pick a photo of your catch for your log. Photos stay on this iPhone."
set_str NSPhotoLibraryAddUsageDescription "Save an image you share from the app to your photos."
plutil -replace ITSAppUsesNonExemptEncryption -bool NO "$PL"   # only standard HTTPS, so no export-compliance questions on each upload

# iPhone only for now (an iPad version needs its own App Store screenshots); version from web/app.js, build number from CI
perl -pi -e 's/TARGETED_DEVICE_FAMILY = "?[0-9,]+"?;/TARGETED_DEVICE_FAMILY = 1;/g' "$PBX"
perl -pi -e "s/MARKETING_VERSION = [^;]+;/MARKETING_VERSION = $VER;/g; s/CURRENT_PROJECT_VERSION = [^;]+;/CURRENT_PROJECT_VERSION = $BUILD;/g" "$PBX"

# icon: every image in the icon set becomes ours, at that image's size (the App Store icon must have no transparency: ours has none)
ICONS=$APP/Assets.xcassets/AppIcon.appiconset
files=("$ICONS"/*.png)
if [ ${#files[@]} -eq 0 ]; then
  mkdir -p "$ICONS"; cp assets/icon-1024.png "$ICONS/AppIcon-1024.png"
  printf '{"images":[{"filename":"AppIcon-1024.png","idiom":"universal","platform":"ios","size":"1024x1024"}],"info":{"author":"xcode","version":1}}\n' > "$ICONS/Contents.json"
else
  for f in "${files[@]}"; do w=$(sips -g pixelWidth "$f" | awk '/pixelWidth/{print $2}'); sips -z "$w" "$w" assets/icon-1024.png --out "$f" >/dev/null; done
fi

# privacy manifest: Apple requires one for apps whose code reads file dates (the Filesystem plugin does); see assets/PrivacyInfo.xcprivacy
cp assets/PrivacyInfo.xcprivacy "$APP/PrivacyInfo.xcprivacy"
if ! grep -q "PrivacyInfo.xcprivacy" "$PBX" && ! grep -q "PBXFileSystemSynchronizedRootGroup" "$PBX"; then   # older-style project: add it to the app target
  ruby -e 'require "xcodeproj"' 2>/dev/null || gem install xcodeproj --no-document >/dev/null 2>&1 || sudo gem install xcodeproj --no-document >/dev/null
  ruby -e 'require "xcodeproj"; p = Xcodeproj::Project.open("ios/App/App.xcodeproj"); t = p.targets.find { |x| x.name == "App" }
    g = p.main_group.find_subpath("App", false) || p.main_group
    unless g.files.any? { |f| f.path == "PrivacyInfo.xcprivacy" }; t.resources_build_phase.add_file_reference(g.new_reference("PrivacyInfo.xcprivacy"), true); p.save; end'
fi

# launch screen: navy with the icon, so the app doesn't open on a white flash
for f in "$APP"/Assets.xcassets/Splash.imageset/*.png; do
  w=$(sips -g pixelWidth "$f" | awk '/pixelWidth/{print $2}'); h=$(sips -g pixelHeight "$f" | awk '/pixelHeight/{print $2}')
  sips -z "$h" "$w" assets/splash-2732.png --out "$f" >/dev/null
done
echo "iPhone project ready: $(plutil -extract CFBundleDisplayName raw "$PL"), version $VER ($BUILD)"
