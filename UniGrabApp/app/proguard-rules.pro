# Rules for youtubedl-android
-keepattributes Signature,InnerClasses,EnclosingMethod
-keep class com.yausername.youtubedl.** { *; }
-keep class com.yausername.youtubedl_android.** { *; }
-keep class com.yausername.ffmpeg.** { *; }
-keep class com.yausername.aria2c.** { *; }
-keep class com.fasterxml.jackson.** { *; }
-keep class org.json.** { *; }

# Keep Apache Commons Compress which is used internally by youtubedl-android
-keep class org.apache.commons.compress.archivers.zip.** { *; }
-keep class org.apache.commons.compress.compressors.** { *; }

# Keep Room compiler generated classes
-keep class * extends androidx.room.RoomDatabase
-dontwarn androidx.room.paging.**

# Suppress warnings for optional desktop Java/XML classes referenced by Jackson & Commons Compress
-dontwarn java.beans.**
-dontwarn org.w3c.dom.bootstrap.**
-dontwarn com.fasterxml.jackson.databind.ext.**
-dontwarn org.tukaani.xz.**
-dontwarn org.apache.commons.compress.**
