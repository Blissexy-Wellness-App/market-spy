# Blissexy-Wellness-App

## 视频内容工作台

新增项目：[映序 · Video Studio](video-studio/README.md)，用于社媒视频选题、脚本写作与版本管理、制作进度跟踪、发布后流量录入与复盘。

```bash
cd video-studio
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

需要 Python 3.10+。已加入管理员登录保护；线上部署见 [部署说明](video-studio/DEPLOYMENT.md)。第一版支持手动录入数据，尚未接入平台账号、自动采集或视频剪辑。

## 🌟 Project Overview
Blissexy Wellness is a comprehensive health and lifestyle ecosystem. This repository serves as the core integration hub for the **Bliss-Alpha** smart hardware, our mobile application, and our AI-driven market research frameworks.

Our mission is to empower users through technology, focusing on **Pelvic Floor Health**, **Postpartum Recovery**, and **Overall Sexual Wellness**.

## 🚀 Key Features & Integration
- **Smart Hardware Sync:** Real-time data processing for the Bliss-Alpha pelvic trainer.
- **AI-Powered Insights:** Utilizing the **OpenClaw Multi-agent Framework** for advanced sentiment analysis and trend tracking.
- **Community Engagement:** Seamless integration with social platforms (including Reddit API via PRAW) to foster healthy, informed dialogues within wellness communities.
- **Privacy-First Design:** State-of-the-art data encryption and user-centric privacy controls.

## 🛠 Technical Stack
- **Frameworks:** React Native / Flutter (Mobile), OpenClaw (AI Agents)
- **Language:** Python 3.10+, JavaScript/TypeScript
- **API Integration:** PRAW (Python Reddit API Wrapper), WooCommerce REST API
- **Optimization:** Technical SEO and performance-driven backend architecture.

## 📂 Project Structure
- `/analytics`: Scripts for market research and data-driven product improvement.
- `/docs`: Documentation for API compliance and user privacy policies.
- `/ui-ux`: Design assets and interface logic (Figma-integrated).

## ⚖️ Compliance & Ethics
We are committed to the **Reddit Responsible Builder Policy**. All data collection is strictly for internal market research and enhancing user experience. We prioritize user consent and data anonymity.

---
*© 2026 Blissexy.com Wellness. Empowering Intimacy through Innovation.*
