# Signing the APK with a fixed key

Android only installs an update over the old app when both are signed with the same key.
Make the key once on your own PC, keep a backup, and give it to GitHub as secrets.
The key never goes in this repository.

## 1. Make the key (once)

`keytool` comes with Java. If Android Studio is installed it is at
`C:\Program Files\Android\Android Studio\jbr\bin\keytool.exe`.

```powershell
keytool -genkeypair -v -keystore astro-release.keystore -alias astro -keyalg RSA -keysize 2048 -validity 10000
```

It asks for a password and your name details. Keep `astro-release.keystore` and the
password somewhere safe (a password manager and a backup drive). If the key is lost,
the next version can only be installed after uninstalling the app.

## 2. Copy the key as text

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("astro-release.keystore")) | Set-Clipboard
```

## 3. Add four secrets on GitHub

Repository > Settings > Secrets and variables > Actions > New repository secret:

| Name | Value |
| --- | --- |
| `ASTRO_KEYSTORE_BASE64` | paste from step 2 |
| `ASTRO_KEYSTORE_PASSWORD` | the password you chose |
| `ASTRO_KEY_ALIAS` | `astro` |
| `ASTRO_KEY_PASSWORD` | the same password (keytool uses one password for both) |

## 4. Build

Actions > Android APK > Run workflow. From then on every build is signed with this key.
If you installed a build made before the secrets existed, uninstall it once before
installing the signed one.
