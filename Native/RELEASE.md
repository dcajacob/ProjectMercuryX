# Project Mercury X 3.1, native Linux OpenGL revision 1

This x86-64 build includes Orbiter, the Qt launchpad, OpenGL, the XRSound bridge, 15 Mercury modules and 18 verified saves. The installer downloads the pinned v3.1 artwork, sounds, manuals, stock simulator data and terrain. It checks each download and verifies the installed engine and scenarios against the flight reports. Internet access is required for installation.

## Install and fly

CI runs on Ubuntu 26.04 x86-64. On that distribution, install the runtime dependencies if needed.

```sh
sudo apt install ca-certificates curl unzip zstd python3 python3-pil libgl1-mesa-dri libglx-mesa0 libglu1-mesa libegl1 libopengl0 libqt6widgets6 qt6-qpa-plugins libxcb-cursor0 libpulse0
```

Download the archive and its checksum to the same directory. Choose a new install path on a drive with room for the stock data and temporary downloads.

```sh
sha256sum -c project-mercury-x-3.1-linux-opengl.1-x86_64.tar.zst.sha256
tar --zstd -xf project-mercury-x-3.1-linux-opengl.1-x86_64.tar.zst
./project-mercury-x-3.1-linux-opengl.1-x86_64/install.sh "$HOME/Games/Mercury-3.1-1"
"$HOME/Games/Mercury-3.1-1/launch-orbiter"
```

In the launcher open **Project Mercury → Reconstructions → Aurora 7 - Carpenter retrofire** for the historical launch. The nominal Aurora 7 remains under **Project Mercury → Historical launch scenarios**. **Mercury - Native Linux Saves** holds the 15 nominal checkpoints and three Carpenter saves, numbered 16 (Earth orbit), 17 (before retrosequence) and 18 (splashdown). Select a scenario and click **Launch**.

The two reports and the scenario checksum manifest are in the installed `qualification/` directory. Carpenter's retrofire reproduces the radar-reconstructed mean attitude. The release qualifies the six crewed missions on Linux OpenGL. Little Joe and Scout flight sequences remain unqualified.

## Credits and source

Original add-on by asbjos, estar, 4th rock and kev shanow. Generated scenarios and saves adapt asbjos's originals under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Original assets retain the terms in chapter 9 of the installed Project Mercury X manual. Mercury source is GPL-3.0-or-later. The release tag provides the corresponding Mercury source. The matching Orbiter revision and build modifications are fixed in the tagged build recipe and workflow. See the installed `licenses/` and `engine/NativeModules/` notice directories. [Mercury source and build recipe](https://github.com/dcajacob/ProjectMercuryX/tree/v3.1-linux-opengl.1) · [Orbiter source](https://github.com/dcajacob/orbiter-cross-platform/tree/f37eeee6ec8a757c9daa07fff0eeeec704d1e655)
