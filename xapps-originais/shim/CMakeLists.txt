# Autor: George Barbosa
# libe42_shim e as xApps originais do FlexRIC ligadas a ele (docs/08 §7.1, E2; docs/01 §B.5).
# As fontes das xApps são as originais, sem alteração (sha256 conferido por build.sh e pelo pod contra
# third_party/xapps/*/SOURCE.md). Elas incluem cabeçalhos por caminho relativo
# ("../../../../src/..."), por isso são copiadas para <FLEXRIC_DIR>/examples/xApp/c/rdl/.
#
# SHIM_BACKEND escolhe o backend (a API E42 é a mesma nos dois):
#   ns3 (padrão): socket Unix com o orquestrador, relógio simulado, E2SM-KPM v2.03 do FlexRIC (e42_shim.c);
#                 executáveis <xapp>_rdl.
#   osc:          Near-RT RIC do O-RAN SC (AppMgr, E2Mgr, SubMgr pela REST, RMR 12050 e 30000), tempo real,
#                 E2SM-KPM v3.00 do FlexRIC, a versão do NORI (e42_shim_osc.c); executáveis <xapp>_osc.
#                 FLEXRIC_BUILD deve apontar para uma árvore do FlexRIC configurada com -DKPM_VERSION=KPM_V3_00.
cmake_minimum_required(VERSION 3.16)
project(rdl_e42_shim C)

set(SHIM_BACKEND "ns3" CACHE STRING "backend do libe42_shim: ns3 ou osc")
set_property(CACHE SHIM_BACKEND PROPERTY STRINGS ns3 osc)
set(FLEXRIC_DIR "$ENV{HOME}/xapps-originais/flexric-orange" CACHE PATH "árvore FlexRIC (ramo oie-ric-taap-xapps, f56d448)")
if(SHIM_BACKEND STREQUAL "osc")
  set(FLEXRIC_BUILD "${FLEXRIC_DIR}/build-kpmv3" CACHE PATH "build da árvore FlexRIC com KPM v3.00 (bibliotecas das SMs)")
  set(KPM_DIR "kpm_sm_v03.00")
  set(KPM_DEF KPM_V3_00)
  set(SUFFIX osc)
else()
  set(FLEXRIC_BUILD "${FLEXRIC_DIR}/build" CACHE PATH "build da árvore FlexRIC (bibliotecas das SMs)")
  set(KPM_DIR "kpm_sm_v02.03")
  set(KPM_DEF KPM_V2_03)
  set(SUFFIX rdl)
endif()
set(XSLICE_SRC "$ENV{HOME}/xapps-originais/xslice-oran/examples/xApp/c/ctrl/xapp_xslice.c" CACHE FILEPATH "xApp xSlice original")
set(ES_SRC "${FLEXRIC_DIR}/examples/xApp/c/orange/xapp_es_with_cell_util.c" CACHE FILEPATH "xApp ES Orange original")
set(RMR_PREFIX "/usr/local" CACHE PATH "prefixo do RMR do O-RAN SC (include/rmr/rmr.h e lib/librmr_si.so); só no backend osc")

set(CMAKE_C_STANDARD 11)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
add_compile_definitions(E2AP_V2 ${KPM_DEF} _GNU_SOURCE)
add_compile_options(-w)  # avisos do código de terceiros não são nossos

set(SRC "${FLEXRIC_DIR}/src")
# Utilitários: as bibliotecas estáticas das SMs já trazem a maioria; aqui só os que faltam nelas.
set(FR_UTIL "${SRC}/util/conf_file.c" "${SRC}/util/time_now_us.c" "${SRC}/util/alg_ds/alg/defer.c")
# só a representação intermediária (ie/); dec/ e enc/ dependem do código ASN.1 gerado
file(GLOB_RECURSE FR_LIB3GPP CONFIGURE_DEPENDS "${SRC}/lib/3gpp/ie/*.c")
file(GLOB_RECURSE FR_LIBSM CONFIGURE_DEPENDS "${SRC}/lib/sm/ie/*.c")
file(GLOB_RECURSE FR_E2AP_TYPES CONFIGURE_DEPENDS "${SRC}/lib/e2ap/v2_03/e2ap_types/*.c")
set(FR_XAPP_IR "${SRC}/xApp/e2_node_arr_xapp.c" "${SRC}/xApp/e2_node_connected_xapp.c"
               "${SRC}/xApp/sm_ran_function.c" "${SRC}/xApp/sm_ran_function_def.c")

set(FR_SM_LIBS
  "${FLEXRIC_BUILD}/src/sm/kpm_sm/${KPM_DIR}/libkpm_sm_static.a"
  "${FLEXRIC_BUILD}/src/sm/rc_sm/librc_sm_static.a"
  "${FLEXRIC_BUILD}/src/sm/mac_sm/libmac_sm_static.a"
  "${FLEXRIC_BUILD}/src/sm/rlc_sm/librlc_sm_static.a"
  "${FLEXRIC_BUILD}/src/sm/pdcp_sm/libpdcp_sm_static.a"
  "${FLEXRIC_BUILD}/src/sm/gtp_sm/libgtp_sm_static.a"
  "${FLEXRIC_BUILD}/src/sm/slice_sm/libslice_sm_static.a"
  "${FLEXRIC_BUILD}/src/sm/tc_sm/libtc_sm_static.a"
  "${FLEXRIC_BUILD}/src/sm/ccc_sm/libccc_sm_static.a")

if(SHIM_BACKEND STREQUAL "osc")
  find_package(CURL REQUIRED)
  find_package(OpenSSL REQUIRED)
  find_library(RMR_LIB rmr_si PATHS "${RMR_PREFIX}/lib" NO_DEFAULT_PATH)
  if(NOT RMR_LIB)
    find_library(RMR_LIB rmr_si REQUIRED)
  endif()
  set(SHIM_SRC e42_shim_osc.c)
  set(SHIM_DEPS ${RMR_LIB} CURL::libcurl OpenSSL::Crypto)
  set(SHIM_INC "${RMR_PREFIX}/include")
else()
  set(SHIM_SRC e42_shim.c simclock.c)
  set(SHIM_DEPS "")
  set(SHIM_INC "")
endif()

add_library(e42_shim SHARED ${SHIM_SRC} ${FR_UTIL} ${FR_LIB3GPP} ${FR_LIBSM} ${FR_E2AP_TYPES} ${FR_XAPP_IR})
target_include_directories(e42_shim PUBLIC "${SRC}" "${CMAKE_CURRENT_SOURCE_DIR}" ${SHIM_INC})
# sem --whole-archive: cada .a das SMs traz cópias dos utilitários; o ligador puxa só o que falta
target_link_libraries(e42_shim PRIVATE -Wl,--start-group ${FR_SM_LIBS} -Wl,--end-group ${SHIM_DEPS} pthread m)
target_link_options(e42_shim PRIVATE -Wl,--no-undefined)

set(STAGE "${FLEXRIC_DIR}/examples/xApp/c/rdl")
file(MAKE_DIRECTORY "${STAGE}")
configure_file("${ES_SRC}" "${STAGE}/xapp_es_with_cell_util.c" COPYONLY)
configure_file("${XSLICE_SRC}" "${STAGE}/xapp_xslice.c" COPYONLY)

foreach(x xapp_es_with_cell_util xapp_xslice)
  add_executable(${x}_${SUFFIX} "${STAGE}/${x}.c")
  target_include_directories(${x}_${SUFFIX} PRIVATE "${SRC}")
  # backend ns3: o shim vem antes da libc, e sleep/usleep/nanosleep/time da xApp resolvem para o relógio simulado.
  # backend osc: tempo real (o shim não sobrepõe nenhuma função da libc).
  target_link_libraries(${x}_${SUFFIX} PRIVATE e42_shim -Wl,--start-group ${FR_SM_LIBS} -Wl,--end-group pthread m)
  set_target_properties(${x}_${SUFFIX} PROPERTIES BUILD_RPATH "$<TARGET_FILE_DIR:e42_shim>")
endforeach()
