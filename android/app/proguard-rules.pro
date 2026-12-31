# ONNX Runtime uses JNI; keep its entry points.
-keep class ai.onnxruntime.** { *; }

# NativeAudio JNI bindings.
-keep class org.ragbaar.hci.NativeAudio { *; }
