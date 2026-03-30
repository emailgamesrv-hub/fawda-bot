#!/bin/bash
echo "==================================="
echo "  FAWDA BOTS - LANCEMENT RENDER"
echo "==================================="

# Lancer main_bot en arrière-plan
python main_bot.py &

# Lancer selfroles_bot en avant-plan (pour que Render ne kill pas le process)
python selfroles_bot.py
