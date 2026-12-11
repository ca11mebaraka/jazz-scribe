Windows: node.exe под runtime/node; Chromium под runtime/browser (chrome.exe/chrome). На non-Windows — fallback `shutil.which('node')`; отдельного macOS portable path в main нет.
