# Public imports for the naming module.
# Other files can do: from pyprotect.naming import opaque_name, builtin_names, zalgoize

from pyprotect.naming.opaque import opaque_name, builtin_names
from pyprotect.naming.zalgo import zalgoize

__all__ = ["opaque_name", "builtin_names", "zalgoize"]
