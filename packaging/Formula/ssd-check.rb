# Homebrew formula for ssd-check.
#
# To publish: copy this file into your `homebrew-tap` repository under
# `Formula/ssd-check.rb`, run `brew bump-formula-pr` (or hand-update url+sha256
# after each PyPI release), and users install with:
#
#   brew tap USERNAME/tap
#   brew install ssd-check
#
# After the first PyPI release, regenerate `url` + `sha256` from the new sdist:
#   curl -sL https://files.pythonhosted.org/packages/source/s/ssd-check/ssd-check-0.1.0.tar.gz \
#     | shasum -a 256

class SsdCheck < Formula
  include Language::Python::Virtualenv

  desc "SMART-driven SSD health vetting tool for macOS — before you buy used"
  homepage "https://github.com/USERNAME/ssd-check"
  url "https://files.pythonhosted.org/packages/source/s/ssd-check/ssd_check-0.1.0.tar.gz"
  sha256 "REPLACE_WITH_RELEASE_ARTIFACT_SHA256"
  license "MIT"

  depends_on "python@3.12"
  depends_on "smartmontools"

  resource "rich" do
    url "https://files.pythonhosted.org/packages/source/r/rich/rich-13.7.1.tar.gz"
    sha256 "REPLACE_WITH_RICH_SDIST_SHA256"
  end

  resource "questionary" do
    url "https://files.pythonhosted.org/packages/source/q/questionary/questionary-2.0.1.tar.gz"
    sha256 "REPLACE_WITH_QUESTIONARY_SDIST_SHA256"
  end

  resource "prompt_toolkit" do
    url "https://files.pythonhosted.org/packages/source/p/prompt_toolkit/prompt_toolkit-3.0.43.tar.gz"
    sha256 "REPLACE_WITH_PROMPT_TOOLKIT_SDIST_SHA256"
  end

  resource "wcwidth" do
    url "https://files.pythonhosted.org/packages/source/w/wcwidth/wcwidth-0.2.13.tar.gz"
    sha256 "REPLACE_WITH_WCWIDTH_SDIST_SHA256"
  end

  resource "markdown-it-py" do
    url "https://files.pythonhosted.org/packages/source/m/markdown-it-py/markdown-it-py-3.0.0.tar.gz"
    sha256 "REPLACE_WITH_MDIT_SDIST_SHA256"
  end

  resource "mdurl" do
    url "https://files.pythonhosted.org/packages/source/m/mdurl/mdurl-0.1.2.tar.gz"
    sha256 "REPLACE_WITH_MDURL_SDIST_SHA256"
  end

  resource "pygments" do
    url "https://files.pythonhosted.org/packages/source/p/pygments/pygments-2.18.0.tar.gz"
    sha256 "REPLACE_WITH_PYGMENTS_SDIST_SHA256"
  end

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match "SSD health check", shell_output("#{bin}/ssd-check --help")
  end
end
