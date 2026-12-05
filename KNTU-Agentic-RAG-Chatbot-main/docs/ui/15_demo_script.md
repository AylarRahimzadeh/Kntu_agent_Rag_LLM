# 10-Minute Thesis Defense & Demo Script (Phase 15.5)

**Target Audience:** Thesis Defense Committee / Supervisor / Examination Board  
**System:** KNTU Agentic-RAG Educational Assistant  
**Estimated Time:** 10 minutes total

---

## Minute 0:00 – 1:30 | Introduction & Public Landing Page
- **Action:** Open browser at `http://localhost:5173/`.
- **Showcase:**
  - Professional branding of K. N. Toosi University of Technology with Persian typography and dark/light mode toggle.
  - Research Prototype Disclaimer at footer (demonstrates scientific integrity per Rule R8).
  - Physical top-right **«ورود به سامانه»** button ensuring consistent navigation across viewports.
  - Explain the 4-step pipeline (*Ask → Retrieve → Rerank/Evaluate → Answer with Citations*).

---

## Minute 1:30 – 4:00 | Student Experience: Grounded Q&A & Multi-turn
- **Action:** Click «ورود به سامانه», log in with student account (`student` / `student123`).
- **Showcase:**
  - Lands directly in `/chat` with animated suggestions.
  - Ask Query 1: *«حداقل نمره قبولی در مقطع کارشناسی چقدر است و مشروطی با چه معدلی اتفاق می‌افتد؟»*
  - Demonstrate **Source Cards** (کارت منبع): click to inspect the exact article, section path, and text span. Point out that answers are 100% grounded without hallucination.
  - Ask Query 2 (Coreference follow-up): *«اگر دو ترم متوالی مشروط شوم چه اتفاقی می‌افتد؟»*
  - Explain how the query condensation and cross-reranker maintain conversational context without losing citation rigor.

---

## Minute 4:00 – 7:30 | Education Officer & Ingestion Wizard Walkthrough
- **Action:** Open Hamburger Drawer (showcase RTL slide and keyboard accessibility), log out, and log in as Education Officer (`admin` / `admin123`).
- **Showcase:**
  - Drawer immediately shows role-adapted items (*«بارگذاری آیین‌نامه»*, *«مدیریت اسناد»*).
  - Navigate to `/officer/ingest` (Intro page explains the human-in-the-loop workflow).
  - Click **«شروع فرآیند بارگذاری»** to enter the 3-Step Wizard:
    1. **Step 1 (Convert):** Upload or choose a regulation PDF. Point out magic-bytes validation, character counts, and heading detection.
    2. **Step 2 (Structure Review):** Showcase the interactive **Hierarchy Tree Viewer**. Highlight how **تبصره (Notes)** are visually structured under their parent articles with clear badges. Show warning checks (e.g., token limit outliers, heading gaps). Show that the officer has full editorial authority before indexing.
    3. **Step 3 (Publish & Index):** Click approve. Show atomic publishing and progress tracking via the Stepper timeline.

---

## Minute 7:30 – 9:00 | Immediate Verification in Chat
- **Action:** Return to chat and ask a question directly related to the newly indexed regulation.
- **Showcase:**
  - The assistant retrieves evidence directly from the new document.
  - Proves atomic indexing and complete lifecycle closing without restarting the system.

---

## Minute 9:00 – 10:00 | Conclusion & Q&A Transition
- **Summary Points:**
  - Hierarchical structure-aware chunking outperforms naive splitters.
  - Anchored cross-reranking makes a 4B model competitive on Persian regulations.
  - Human-in-the-loop wizard solves real university deployment concerns.
- **Invite questions from the committee.**
