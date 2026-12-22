[app]
title = Astro
package.name = astro
package.domain = io.github.vishpro
source.dir = .
source.include_exts = py,yaml,gz,ttf
source.exclude_dirs = tests,tools,samples,bin,.buildozer,.github,recipes,.astro-private,out
source.exclude_patterns = cli.py,buildozer.spec
version = 0.22.0
requirements = python3,kivy==2.3.0,pyyaml,tzdata,pyswisseph,openssl,certifi
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a, x86_64
android.accept_sdk_license = True
android.allow_backup = False
android.release_artifact = apk
android.debug_artifact = apk
p4a.branch = v2024.01.21
p4a.local_recipes = ./recipes

[buildozer]
log_level = 2
warn_on_root = 0
