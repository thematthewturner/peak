"""The template families, one module each. ALL is the registry order."""
from .circle_standard_form import CircleStandardForm
from .cofunction_trig import CofunctionTrig
from .discriminant_k import DiscriminantK
from .exp_base_rate import ExpBaseRate
from .hidden_powers import HiddenPowers
from .linear_system_constant import LinearSystemConstant
from .percent_change_chain import PercentChangeChain
from .quad_vertex_value import QuadVertexValue
from .radical_extraneous import RadicalExtraneous
from .sum_product_roots import SumProductRoots

ALL = [
    QuadVertexValue(),
    ExpBaseRate(),
    HiddenPowers(),
    SumProductRoots(),
    DiscriminantK(),
    RadicalExtraneous(),
    LinearSystemConstant(),
    PercentChangeChain(),
    CircleStandardForm(),
    CofunctionTrig(),
]
