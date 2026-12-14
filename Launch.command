#!/bin/zsh
cd -- "${0:A:h}"
if [[ -d "../Slide Sections.app" ]]; then
  exec /usr/bin/open "../Slide Sections.app"
fi
exec /usr/bin/env python3 app.py
