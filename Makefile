# Makefile para el Sistema Pescanova

# Variables
PYTHON = python3
PIP = pip3
REQUIREMENTS = requirements.txt
MAIN_SCRIPT = pescanova.py

.PHONY: help install run clean

help:
	@echo "Comandos disponibles:"
	@echo "  make install    - Instalar dependencias"
	@echo "  make run        - Ejecutar el programa principal"
	@echo "  make clean      - Limpiar archivos temporales"
	@echo "  make help       - Mostrar esta ayuda"

install:
	@echo "Instalando dependencias..."
	$(PIP) install -r $(REQUIREMENTS)
	@echo "Dependencias instaladas correctamente."

run:
	@echo "Ejecutando el Sistema Unificado de Gestión..."
	$(PYTHON) $(MAIN_SCRIPT)

clean:
	@echo "Limpiando archivos temporales..."
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.log" -delete
	@echo "Limpieza completada."

# Instalar y ejecutar
setup: install run

# Comando por defecto
.DEFAULT_GOAL := help