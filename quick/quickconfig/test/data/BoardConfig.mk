# Test BoardConfig.mk for quickconfig self-test
# Allwinner V861 Platform Test Configuration

export LICHEE_CHIP:=v861
export LICHEE_BOARD:=test_board
export LICHEE_ARCH:=riscv
export LICHEE_LINUX_DEV:=openwrt

# Kernel configuration
export LICHEE_KERN_VER:=linux-6.6-xuantie
export LICHEE_KERN_DEFCONF:=sun8iw20p1smp_defconfig

# Bootloader configuration
export LICHEE_BRANDY_VER:=2.0
export LICHEE_BRANDY_UBOOT_VER:=2023
export LICHEE_BRANDY_DEFCONF:=sun8iw20p1_defconfig

# Platform configuration
export LICHEE_PLAT:=tina
export LICHEE_FLASH:=nor

# Toolchain configuration
export LICHEE_COMPILER_TAR:=riscv32/Xuantie-900-gcc-linux-6.6.0-glibc-x86_64-V2.10.2.tar.gz

# Test variable for modification test
export LICHEE_TEST_VAR:=default_value