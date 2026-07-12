# 🚀 PinAffiliate AI: Multi-Platform Affiliate & Social Media Automation Hub

[![Python Version](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![Playwright](https://img.shields.io/badge/playwright-v1.40%2B-green.svg)](https://playwright.dev/python/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](http://makeapullrequest.com)

**PinAffiliate AI** is a professional-grade, modular desktop automation platform designed to turn raw e-commerce products (Amazon, Etsy, Shopify, etc.) into high-performing, visual marketing assets scheduled natively across **Pinterest**, **Instagram**, and **YouTube Shorts**—all driven by advanced PIL graphic templating and generative AI copywriting (Google Gemini, OpenAI, Ollama).

---

## 🗺️ Architectural Workflow

```mermaid
graph TD
    A[Amazon Cart/ASIN Import] -->|Scraper Plugin| B[Product Raw Metadata]
    B -->|Smart-Cart Sync| C[SQLite Database Cache]
    C -->|Affiliate Resolver| D[Affiliate Link Formatting]
    D -->|AI Engine| E[SEO Title, Captions & Hashtags]
    E -->|PIL Graphics Engine| F[Vertical Video Reels & Image Cards]
    F -->|Unified Browser Queue| G[Browser Profile / Playwright Session]
    G -->|Native Platform Scheduler| H[Pinterest Pins]
    G -->|Native Platform Scheduler| I[Instagram Reels]
    G -->|Native Platform Scheduler| J[YouTube Shorts]
    
    style A fill:#ff9900,stroke:#333,stroke-width:2px,color:#000
    style F fill:#85ea2d,stroke:#333,stroke-width:2px,color:#000
    style H fill:#bd081c,stroke:#fff,stroke-width:1px,color:#fff
    style I fill:#e1306c,stroke:#fff,stroke-width:1px,color:#fff
    style J fill:#ff0000,stroke:#fff,stroke-width:1px,color:#fff
```

---

## 🔥 Key Features

- 🛒 **Decoupled Job Campaigns**: Import entire Amazon carts. Scraping, affiliate mapping, AI content generation, graphic rendering, and publishing are executed in decoupled, modular steps.
- 🎨 **Pillow Creative Studio**: Automatically autocrops raw images, compiles multi-image grids, pads vertical `1000x1500` templates, overlay cards, and compiles stunning Reels or shorts.
- 🤖 **Multi-Provider AI Copywriter**: Connects natively to OpenAI (GPT-4), Google Gemini (Gemini Pro), or local offline model inference via Ollama.
- 📅 **True Native Platform Scheduling**: Automatically toggles the **native scheduling options** inside Pinterest, Instagram Studio, and YouTube Studio interfaces. No external API limits or app-side polling required.
- 🚀 **Smart Browser Profiling & Persistence**: Locks active Chrome/Edge profiles via symbolic junctions to reuse active login sessions, bypass cookies, and avoid headless verification blocks.
- 🚦 **Staggered & Randomized Scheduling**: Automatically spaces schedules sequentially starting from current time + a randomized delay (e.g. 45 to 80 minutes) to prevent spam flags.
- 📡 **Offline Resiliency & Backups**: Dynamic connectivity listeners pause scheduling when internet connection drops and resume safely. Database manager executes rolling backup points on every change.

---

## 📂 Codebase Directory Structure

```text
AmazonPinterestBot/
├── src/
│   ├── core/                # Profile managers, backup engine, scheduler thread
│   ├── database/            # SQLite interface and schema migrations
│   ├── plugins/             # Extensible plugin source/destination scripts
│   │   ├── sources/         # Amazon multi-marketplace scraper
│   │   ├── destinations/    # Pinterest, Instagram, & YouTube Shorts automation
│   │   ├── affiliate/       # Pluggable tracking link formatting
│   │   └── ai/              # Gemini, OpenAI, and Ollama providers
│   ├── downloader/          # Image PIL cropping & canvas designer templates
│   ├── reports/             # Campaign report exporters (CSV, Excel, PDF, HTML)
│   ├── gui/                 # CustomTkinter Slate Dark UI Views
│   └── utils/               # Connectivity checkers
├── database/                # SQLite database and rolling timestamped backups
├── downloads/               # Raw scraped files and designed vertical Pins
├── reports/                 # Campaign export reports (CSV, JSON, Excel, PDF, HTML)
├── main.py                  # Entry boot loader
├── verify_all.py            # Unit test verification suite
└── requirements.txt         # Dependencies manifest
```

---

## 🛠️ Getting Started

### 📋 Prerequisites

- **Python 3.10+** (Python 3.12 recommended)
- **Google Chrome** or **Microsoft Edge** browser installed.

### 📥 Installation & Setup

1. **Clone the repository**:
   ```bash
   git clone https://github.com/yourusername/AmazonPinterestBot.git
   cd AmazonPinterestBot
   ```

2. **Install python packages**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Initialize Playwright browser binaries**:
   ```bash
   playwright install chromium
   ```

4. **Verify Your Environment**:
   Run the verification script to run database schema migrations, verify dependencies, and validate graphic modules:
   ```bash
   python verify_all.py
   ```

5. **Launch PinAffiliate AI**:
   ```bash
   python main.py
   ```

---

## ⚙️ Configuration & Extension

### Pluggable Platform Scheduler
To add support for a new publishing channel (e.g. TikTok, Twitter/X), create a new class under `src/plugins/destinations/` implementing the destination hook interfaces:
- `publish(self, page, pin_data, profile)`

---

## 🤝 Contributing

Contributions are welcome! Please follow these guidelines:
1. Fork the Project.
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`).
3. Commit your Changes (`git commit -m 'Add some AmazingFeature'`).
4. Push to the Branch (`git push origin feature/AmazingFeature`).
5. Open a Pull Request.

---

## 📄 License

Distributed under the MIT License. See `LICENSE` for more information.
