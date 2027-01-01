# Yeek.bg

Remove the background from your photos on your own PC. Your photos are never uploaded, and it works without internet once it's set up.

![The Yeek.bg start page](docs/start.jpg)

## What it does

- **Cuts out the subject** and saves a PNG at the photo's original size, with a clear, white, colored or picture background.
- **Handles many photos at once.** Each one gets its own progress bar.
- **Shows before and after** with a line you can drag.
- **Compares all four modes** side by side, so you can pick the best result.
- **Settings** for light or dark, colors, animations, the default mode, and speed details.

![A cut-out in Yeek.bg](docs/cutout.jpg)

## Which mode to use

| Mode | Best for | Time per photo* | Model |
|---|---|---|---|
| Fast | Simple photos, or many at once | about 0.5 s | BiRefNet_lite |
| **Quality** | Most photos | about 1 s | BiRefNet |
| Max | Fine detail in large photos | 5 to 12 s | BiRefNet_HR |
| Hair & fur | Hair, fur and see-through things | 5 to 12 s | BiRefNet_HR-matting |

\* On a laptop with an RTX 3050 Ti (4 GB). Switching modes adds a few seconds, because only one model is kept in memory.

If a photo looks wrong in one mode, try **Compare**. No mode wins every time.

## What you need

- Windows 10 or 11
- An NVIDIA graphics card with 4 GB of memory: GTX 16 series, RTX 20 series or newer, with an up-to-date driver. Without one it should still work, but slowly.
- About 5 GB of free RAM for Max and Hair & fur. Without a supported card, they need about 15 GB.
- Python 3.15
- The [Microsoft Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe). Most PCs already have it.
- About 10 GB of free disk space during setup, and 5 GB after

## Setting it up

You only do this once on each PC.

1. Install [Python 3.15](https://www.python.org/downloads/).
2. Get the code: click **Code**, then **Download ZIP** on GitHub and unzip it. Or, with Git:

   ```powershell
   git clone https://github.com/shadowsnow124/Yeek.bg.git
   ```

3. Double-click `Setup.bat` in the folder. It installs the libraries and downloads the AI models, about 3.5 GB in all.

Everything stays inside this folder, so your main Python isn't touched. If Setup stops halfway, run it again and it carries on. To remove Yeek.bg, delete the folder.

<details>
<summary>Setting it up by hand</summary>

In PowerShell, inside the folder:

```powershell
py -3.15 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe get_models.py
```

`get_models.py` fetches fixed versions of the models and checks every file. That matters because the models come with code that runs on your PC.

</details>

## Using it

Double-click `Yeek.bg.bat`. Your browser opens with the app. Keep the black window open while you use it, and close it to quit.

Add photos with the button, by dropping them on the page, or by pasting with **Ctrl+V**. **Ctrl+O** opens the file picker. Click the name in the corner to go back to the start page; your photos stay open. Photos stay in memory only, so save what you want to keep before you close the black window.

## If something goes wrong

- **"Max needs about 5 GB of free memory"** (or Hair & fur): close some programs and press Retry, or use Quality.
- **"The model isn't on this PC yet":** run `Setup.bat` again.
- **"No supported NVIDIA card was found":** update the card's driver. Cards older than the GTX 16 series aren't supported, so cut-outs run on the processor.
- **"Made with Fast instead":** the graphics card ran out of memory. Close games or other heavy programs, then press Retry.
- **"Another program is using port 8765":** close that program, then start Yeek.bg again.
- **A pale outline or leftover background:** try another mode with Compare.

## How it works

The page talks to a small web server on your own PC (`127.0.0.1`), which other computers can't reach. The server runs the models with PyTorch.

1. The model marks which pixels belong to the subject.
2. If the subject is small in the photo, the app zooms in and looks again.
3. Leftover background color is cleaned from the edges.

| File | What it does |
|---|---|
| `Setup.bat` | Sets everything up on a new PC |
| `Yeek.bg.bat` | Starts the app |
| `get_models.py` | Downloads and checks the models |
| `app.py` | The program that `Yeek.bg.bat` runs |
| `yeek/engine.py` | Loads and runs the models |
| `yeek/images.py` | Opens photos, cleans edges, adds backgrounds |
| `yeek/server.py` | The local web server |
| `yeek/worker.py` | Keeps PyTorch on the main thread, where it is stable |
| `yeek/static/` | The page |

To run the tests:

```powershell
.venv\Scripts\python.exe -m unittest
```

## Credits

- Models: [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) by Peng Zheng and others, MIT license
- Font: [Inter](https://rsms.me/inter/) by Rasmus Andersson, [SIL Open Font License](docs/licenses/Inter-OFL.txt)
