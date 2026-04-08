from pybind11.setup_helpers import Pybind11Extension, build_ext
from setuptools import setup

ext_modules = [
    Pybind11Extension(
        "src.orderbook._cpp_orderbook",
        sources=[
            "cpp/src/orderbook.cpp",
            "cpp/src/bindings.cpp",
        ],
        include_dirs=["cpp/include"],
        cxx_std=20,
    ),
]

setup(
    ext_modules=ext_modules,
    cmdclass={"build_ext": build_ext},
)
