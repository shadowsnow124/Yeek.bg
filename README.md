<a id="readme-top"></a>

<!-- PROJECT SHIELDS -->
[![Contributors][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![MIT License][license-shield]][license-url]

<!-- PROJECT LOGO -->
<br />
<div align="center">
  <a href="https://github.com/shadowsnow124/Yeek.bg">
    <img src="docs/logo.svg" alt="Yeek.bg logo" width="96" height="96">
  </a>

  <h1 align="center">Yeek.bg</h1>

  <p align="center">
    Remove the background from your photos, on your own PC.
    <br />
    <a href="#getting-started"><strong>Get started »</strong></a>
    <br />
    <br />
    <a href="#usage">How to Use It</a>
    &middot;
    <a href="https://github.com/shadowsnow124/Yeek.bg/issues/new?labels=bug">Report Bug</a>
    &middot;
    <a href="https://github.com/shadowsnow124/Yeek.bg/issues/new?labels=enhancement">Request Feature</a>
  </p>
</div>

<!-- TABLE OF CONTENTS -->
<details>
  <summary>Table of Contents</summary>
  <ol>
    <li>
      <a href="#about-the-project">About The Project</a>
      <ul>
        <li><a href="#built-with">Built With</a></li>
      </ul>
    </li>
    <li>
      <a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
      </ul>
    </li>
    <li>
      <a href="#usage">Usage</a>
      <ul>
        <li><a href="#which-mode-to-use">Which Mode to Use</a></li>
        <li><a href="#troubleshooting">Troubleshooting</a></li>
      </ul>
    </li>
    <li><a href="#tested-on">Tested On</a></li>
    <li><a href="#how-it-works">How It Works</a></li>
    <li><a href="#contributing">Contributing</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#contact">Contact</a></li>
    <li><a href="#acknowledgments">Acknowledgments</a></li>
  </ol>
</details>

<!-- ABOUT THE PROJECT -->
## About The Project

[![The Yeek.bg start page][start-screenshot]](#usage)

Most background removers upload your photos to a website. Yeek.bg runs the AI on your own PC, so your photos are never uploaded. Once it's set up, it works without internet.

What it does:
* **Cuts out the subject** and saves a PNG at the photo's original size, with a clear, white, colored or picture background
* **Handles many photos at once**, each with its own progress bar
* **Shows before and after** with a line you can drag
* **Compares all four modes** side by side, so you can pick the best result
* **Shows live CPU, RAM and GPU use**, if you turn it on in Settings
* **Has settings** for light or dark, colors, animations, the default mode and speed details

<p align="right">(<a href="#readme-top">back to top</a>)</p>

### Built With

* [![Python][Python-badge]][Python-url]
* [![PyTorch][PyTorch-badge]][PyTorch-url]
* [![Transformers][Transformers-badge]][Transformers-url]
* [![HTML, CSS and JavaScript][Web-badge]][Web-url]

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- GETTING STARTED -->
## Getting Started

You only need to do this once on each PC.

### Prerequisites

* Windows 10 or 11
* [Python 3.15](https://www.python.org/downloads/)
* An NVIDIA graphics card with 4 GB of memory: GTX 16 series, RTX 20 series or newer, with an up-to-date driver. Without one it should still work, but slowly.
* About 5 GB of free RAM for the Max and Hair & fur modes. Without a supported card, they need about 15 GB.
* About 10 GB of free disk space during setup, and 5 GB after
* The [Microsoft Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe). Most PCs already have it.

### Installation

1. Get the code. Click **Code**, then **Download ZIP** at the top of this page and unzip it. Or, with Git:
   ```sh
   git clone https://github.com/shadowsnow124/Yeek.bg.git
   ```
2. Open the folder and double-click `Setup.bat`. It installs the libraries and downloads the AI models, about 3.5 GB in all.
3. Double-click `Yeek.bg.bat` to start.

Everything stays inside the folder, so your main Python isn't touched. If Setup stops halfway, run it again and it carries on. To remove Yeek.bg, delete the folder.

<details>
  <summary>Install it by hand instead</summary>

In PowerShell, inside the folder:

```powershell
py -3.15 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe get_models.py
```

`get_models.py` fetches fixed versions of the models and checks every file. That matters because the models come with code that runs on your PC.

</details>

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- USAGE EXAMPLES -->
## Usage

[![A cut-out in Yeek.bg][cutout-screenshot]](#usage)

1. Double-click `Yeek.bg.bat`. It checks that all files and models are there, then opens the app in your browser. Keep the black window open while you use it.
2. Add photos with the button, drop them on the page, or paste with **Ctrl+V**. **Ctrl+O** opens the file picker.
3. Pick a mode, then drag the line to check the result.
4. Choose a background and click **Save PNG**.

Photos are kept in memory only, so save what you want before you close the black window. Click the name in the corner to go back to the start page; your photos stay open.

### Which Mode to Use

| Mode | Best for | Time per photo* | Model |
|---|---|---|---|
| Fast | Simple photos, or many at once | about 0.5 s | BiRefNet_lite |
| **Quality** (default) | Most photos | about 1 s | BiRefNet |
| Max | Fine detail in large photos | 5 to 12 s | BiRefNet_HR |
| Hair & fur | Hair, fur and see-through things | 5 to 12 s | BiRefNet_HR-matting |

\* On [this laptop](#tested-on). Switching modes adds a few seconds, because only one model is kept in memory.

No mode wins every time. If a photo looks wrong, try **Compare**. To compare every photo you open, choose Compare as the default mode in Settings.

### Troubleshooting

| What you see | What to do |
|---|---|
| "Max needs about 5 GB of free memory" (or Hair & fur) | Close some programs and press Retry, or use Quality. |
| "MISSING" or "DAMAGED" next to a model when starting | Type Y to download it again. With N, the other modes still work. |
| "MISSING OR OLD" next to Libraries | Run `Setup.bat` again. |
| "The model isn't on this PC yet" | Run `Setup.bat` again. |
| "No supported NVIDIA card was found" | Update the card's driver. Cards older than the GTX 16 series aren't supported, so the slower processor is used. |
| "Made with Fast instead" | The graphics card ran out of memory. Close games or other heavy programs, then press Retry. |
| "Another program is using port 8765" | Close that program, then start Yeek.bg again. |
| A pale outline or leftover background | Try another mode with Compare. |

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- TESTED ON -->
## Tested On

Yeek.bg was built and tested on one laptop:

| Part | Details |
|---|---|
| Graphics card | NVIDIA GeForce RTX 3050 Ti Laptop, 4 GB |
| Processor | AMD Ryzen 7 4800H |
| RAM | 16 GB |
| System | Windows 11 Home, 64-bit |
| NVIDIA driver | 621.47 |
| Software | Python 3.15.2, PyTorch 2.14.1 (CUDA 13.0) |

It hasn't been tested on other PCs yet, or without an NVIDIA card. If you try it on yours, [tell me how it went](https://github.com/shadowsnow124/Yeek.bg/issues).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- HOW IT WORKS -->
## How It Works

The page talks to a small web server on your own PC (`127.0.0.1`), which other computers can't reach. The server runs the models with PyTorch.

1. The model marks which pixels belong to the subject.
2. If the subject is small in the photo, the app zooms in and looks again.
3. Leftover background color is cleaned from the edges.

<details>
  <summary>What each file does</summary>

| File | What it does |
|---|---|
| `Setup.bat` | Sets everything up on a new PC |
| `Yeek.bg.bat` | Starts the app |
| `check.py` | Checks the files, libraries and models, then starts the app |
| `get_models.py` | Downloads and checks the models |
| `app.py` | Starts the local server and opens the page |
| `yeek/engine.py` | Loads and runs the models |
| `yeek/images.py` | Opens photos, cleans edges, adds backgrounds |
| `yeek/server.py` | The local web server |
| `yeek/monitor.py` | Reads CPU, RAM and GPU use for the live monitor |
| `yeek/worker.py` | Keeps PyTorch on the main thread, where it is stable |
| `yeek/static/` | The page |

</details>

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTRIBUTING -->
## Contributing

Found a bug or have an idea? [Open an issue](https://github.com/shadowsnow124/Yeek.bg/issues). To change the code yourself:

1. Fork the project
2. Create a branch (`git checkout -b my-change`)
3. Make your change and run the tests (`.venv\Scripts\python.exe -m unittest`)
4. Commit it (`git commit -m "Describe the change"`)
5. Push the branch (`git push origin my-change`)
6. Open a pull request

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- LICENSE -->
## License

Distributed under the MIT License. See [LICENSE](LICENSE) for the full text. The models and the font have their own licenses, listed under [Acknowledgments](#acknowledgments).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTACT -->
## Contact

[@shadowsnow124](https://github.com/shadowsnow124) on GitHub

Project link: [https://github.com/shadowsnow124/Yeek.bg](https://github.com/shadowsnow124/Yeek.bg)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- ACKNOWLEDGMENTS -->
## Acknowledgments

* [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) by Peng Zheng and others, the AI models (MIT license)
* [Inter](https://rsms.me/inter/) by Rasmus Andersson, the font ([SIL Open Font License](docs/licenses/Inter-OFL.txt))
* [Best-README-Template](https://github.com/othneildrew/Best-README-Template) by Othneil Drew, the layout of this page
* [Shields.io](https://shields.io), the badges

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- MARKDOWN LINKS & IMAGES -->
[contributors-shield]: https://img.shields.io/github/contributors/shadowsnow124/Yeek.bg.svg?style=for-the-badge
[contributors-url]: https://github.com/shadowsnow124/Yeek.bg/graphs/contributors
[forks-shield]: https://img.shields.io/github/forks/shadowsnow124/Yeek.bg.svg?style=for-the-badge
[forks-url]: https://github.com/shadowsnow124/Yeek.bg/network/members
[stars-shield]: https://img.shields.io/github/stars/shadowsnow124/Yeek.bg.svg?style=for-the-badge
[stars-url]: https://github.com/shadowsnow124/Yeek.bg
[issues-shield]: https://img.shields.io/github/issues/shadowsnow124/Yeek.bg.svg?style=for-the-badge
[issues-url]: https://github.com/shadowsnow124/Yeek.bg/issues
[license-shield]: https://img.shields.io/github/license/shadowsnow124/Yeek.bg.svg?style=for-the-badge
[license-url]: LICENSE
[start-screenshot]: docs/start.jpg
[cutout-screenshot]: docs/cutout.jpg
[Python-badge]: https://img.shields.io/badge/Python_3.15-3776AB?style=for-the-badge&logo=python&logoColor=white
[Python-url]: https://www.python.org/
[PyTorch-badge]: https://img.shields.io/badge/PyTorch-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white
[PyTorch-url]: https://pytorch.org/
[Transformers-badge]: https://img.shields.io/badge/Transformers-FFD21E?style=for-the-badge&logo=huggingface&logoColor=black
[Transformers-url]: https://huggingface.co/docs/transformers
[Web-badge]: https://img.shields.io/badge/HTML_CSS_JavaScript-B9146F?style=for-the-badge&logo=html5&logoColor=white
[Web-url]: https://developer.mozilla.org/
