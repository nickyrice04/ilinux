// Use the MLX C++ API for the local worker. Configure a fresh process only.
#include <nanobind/nanobind.h>
#include "mlx/compile.h"
NB_MODULE(eye_tape,m){
    m.def("capture",[](){mlx::core::set_compile_mode(mlx::core::CompileMode::no_simplify);});
}
