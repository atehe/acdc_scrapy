from typing import Dict, List


def arglist_to_dict(arglist: List[str]) -> Dict[str, str]:
    """Convert a list of arguments like
    ['arg1=val1', 'arg2=val2', ...] to a dict
    """

    return dict(
        arg.split("=", 1)
        for i, arg in enumerate(arglist)
        if arglist[i - 1] == "-a" and i > 0
    )
