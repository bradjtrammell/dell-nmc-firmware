# Build and flash from a Docker host

Tested logic only: this procedure was written without access to Docker or the card. Read the output of each step.

Requirements on the Docker host: Docker, `curl`, `git`, `sha256sum`, and Dell's official `NMC_Firmware_01_18_0005_X2JYN.zip` (SHA-256 `7190e0b41be5af5f0e26819ccc73a69e13748273ec5504685c1522b293183866`). The card needs **Firmware upgrade enabled** (Access page) and a known login.

```bash
git clone -b fix/access-control-session https://github.com/bradjtrammell/dell-nmc-firmware.git
cd dell-nmc-firmware
cp deploy/deploy.env.example deploy/deploy.env      # set DELL_ZIP to the archive path
deploy/deploy.sh build                               # tests + offline build; never contacts the card
deploy/deploy.sh flash                               # prompts for the card password and the card address
```

`build` stops if the Dell archive hash is wrong, any test fails, terser was not used, or the image exceeds Dell's 1,517,029-byte limit. `flash` refuses unless the card authenticates and you type its address. A 302 after upload is not success: the card's `/app_upload.htm` must show `SUCCESS : Firmware was successfully written in FLASH`.

Recovery if the card does not return: serial Settings port, see `serial-settings-port.md`.
