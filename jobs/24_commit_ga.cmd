@echo off
REM Job 24 - commit the graphical-abstract script and output (D16.4), move tag results-v1, backup. ~1 min.
cd /d "D:\VANET_Journal"
git add scripts/make_graphical_abstract.py paper_artifacts/figures/graphical_abstract.pdf paper_artifacts/figures/graphical_abstract.png docs/decisions.md jobs/24_commit_ga.cmd > jobs\24_commit_ga.log 2>&1
git commit -m "Graphical abstract generated from paper artifacts (D16.4)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> jobs\24_commit_ga.log 2>&1
git tag -f results-v1 >> jobs\24_commit_ga.log 2>&1
git push backup main --tags -f >> jobs\24_commit_ga.log 2>&1
robocopy paper_artifacts E:\VANET_Journal_backup_files\paper_artifacts /E /NFL /NDL /NJH /NJS >> jobs\24_commit_ga.log 2>&1
echo DONE> jobs\24_commit_ga.status
