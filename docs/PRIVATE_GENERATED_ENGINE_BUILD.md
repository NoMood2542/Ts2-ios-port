# Private iOS generated-engine build stage

`tools/ios_build_generated_engine.py` is the next CI stage after the private Windows lift bundle exists.

Inputs:

- `sims2-ios-generated-source.zip` from `prepare_sims2_ios_lift.ps1`
- `ios-host-object-report.json` and the host object files
- `ios-renderer-object-report.json` and the renderer/MojoShader object files
- the pinned glslang and MoltenVK static libraries

It compiles the generated Sims2EP9 and ijl15 C sources for `arm64-apple-ios16.0`, combines those objects with the audited host and renderer objects into `libS2Engine.a`, and checks that every `_sub_*` and `_recomp_dispatch_*` symbol is resolved.

This is not yet the final UIKit app link. The iOS bridge sources, OpenGLES/Metal/Audio frameworks, and actual app target still need a final link test. Keep the generated bundle and resulting engine archive in a private build workspace.
