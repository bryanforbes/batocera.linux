################################################################################
#
# gtk4-layer-shell
#
################################################################################

GTK4_LAYER_SHELL_VERSION = 1.3.0
GTK4_LAYER_SHELL_SITE = $(call github,wmww,gtk4-layer-shell,v$(GTK4_LAYER_SHELL_VERSION))
GTK4_LAYER_SHELL_LICENSE = MIT
GTK4_LAYER_SHELL_LICENSE_FILES = LICENSE
GTK4_LAYER_SHELL_INSTALL_STAGING = YES

GTK4_LAYER_SHELL_CONF_OPTS = \
	-Dintrospection=true \
	-Dvapi=false \
	-Dtests=false \
	-Dexamples=false \
	-Ddocs=false

# host-wayland is for wayland-scanner
GTK4_LAYER_SHELL_DEPENDENCIES = host-pkgconf host-wayland libgtk4 wayland wayland-protocols

$(eval $(meson-package))
