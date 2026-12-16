Name:           vm-mod-server-updater
Version:        0.1.0
Release:        1%{?dist}
Summary:        Valheim pre-launcher & mod sync manager
License:        MIT
URL:            https://github.com/netovieira/vm-mod-server-updater
Source0:        %{name}-%{version}.tar.gz
BuildArch:      x86_64
%global _debuginfo_packages %{nil}
%define __debug_package %{nil}
%define __os_install_post %{nil}
%define __spec_install_post %{nil}
Requires:       python3 >= 3.10
Requires:       python3-tkinter
Requires:       wget
Requires:       ca-certificates

%description
Pre-launcher para Valheim (BepInEx) que sincroniza mods por servidor,
aplica perfil isolado com segurança e abre o jogo via Steam.
Configura a Steam para abrir o launcher ao clicar em Jogar.
Instala o BepInEx e a DLL do companion mod na pasta do jogo/servidor.

%prep
%setup -q

%build
# Nenhuma compilação necessária para a parte Python.
# A DLL do companion C# é incluída pré-compilada do release do GitHub Actions.

%install
mkdir -p %{buildroot}/opt/%{name}
mkdir -p %{buildroot}/usr/bin
mkdir -p %{buildroot}/usr/share/applications
mkdir -p %{buildroot}/usr/share/doc/%{name}

cp -a src %{buildroot}/opt/%{name}/
cp -a pyproject.toml README.md DESIGN.md PRODUCT.md TODO.md %{buildroot}/opt/%{name}/
for d in scripts companion-mod examples docs packaging; do
  [ -d "$d" ] && cp -a "$d" %{buildroot}/opt/%{name}/
done

install -m 755 packaging/debian/usr/bin/vm-mod-server-updater %{buildroot}/usr/bin/
install -m 644 packaging/debian/usr/share/applications/vm-mod-server-updater.desktop %{buildroot}/usr/share/applications/
install -m 644 README.md %{buildroot}/usr/share/doc/%{name}/

# Limpar pycache
find %{buildroot}/opt/%{name} -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
find %{buildroot}/opt/%{name} -type f -name '*.pyc' -delete 2>/dev/null || true

%files
/opt/%{name}
/usr/bin/vm-mod-server-updater
/usr/share/applications/vm-mod-server-updater.desktop
/usr/share/doc/%{name}/README.md

%post
# Descobrir instalações do Valheim e configurar
if [ -x /usr/bin/vm-mod-server-updater ]; then
    /usr/bin/vm-mod-server-updater configure-steam || true
fi

%changelog
* Tue Dec 15 2026 Anthero Vieira Neto <antherovn@gmail.com> - 0.1.0-1
- Primeira release do instalador RPM
