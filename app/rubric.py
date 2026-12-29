"""Rúbrica de calidad: única fuente de verdad, usada en el prompt del Supervisor
y por el nodo Validation."""
RUBRIC = """\
1. FUENTES: las notas de investigación contienen al menos 2 hechos, cada uno con [Fuente: ...].
2. DATOS: el análisis incluye cifras concretas obtenidas de las herramientas (no inventadas).
3. CONCLUSIÓN: el análisis termina con una conclusión explícita que responde la pregunta.
4. COHERENCIA: la conclusión es consistente con las notas y con las cifras.
"""
