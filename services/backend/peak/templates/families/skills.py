"""Official skill ids the families map to (computed with taxonomy.skill_id so they can't drift)."""
from ...taxonomy import skill_id

NONLINEAR_FUNCTIONS = skill_id("advanced_math", "Nonlinear functions")
EQUIVALENT_EXPRESSIONS = skill_id("advanced_math", "Equivalent expressions")
NONLINEAR_EQUATIONS = skill_id(
    "advanced_math", "Nonlinear equations in one variable and systems of equations in two variables")
LINEAR_SYSTEMS = skill_id("algebra", "Systems of two linear equations in two variables")
PERCENTAGES = skill_id("problem_solving_data_analysis", "Percentages")
CIRCLES = skill_id("geometry_trigonometry", "Circles")
RIGHT_TRIANGLE_TRIG = skill_id("geometry_trigonometry", "Right triangles and trigonometry")
