"""Build standalone skill folders using explicit per-skill asset allowlists."""
import argparse
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Extend this mapping when a later approved stage adds a skill.
PACKAGES = {'purchase-prices': {
    'skills/purchase-prices/SKILL.md': 'SKILL.md',
    'skills/purchase-prices/roles/offer-finder.md': 'roles/offer-finder.md',
    'skills/purchase-prices/roles/variant-checker.md': 'roles/variant-checker.md',
    'skills/purchase-prices/roles/price-analyst.md': 'roles/price-analyst.md',
    'scripts/prices.py': 'scripts/prices.py',
    'working-rules.md': 'working-rules.md',
    'roles/verifier.md': 'roles/verifier.md',
    'scripts/exchange.py': 'scripts/exchange.py',
    'tests/fixtures/offers.json': 'examples/offers.json',
}}
PACKAGES['purchase-specs'] = {
    'scripts/prices.py': 'scripts/prices.py',
    'skills/purchase-specs/SKILL.md': 'SKILL.md',
    'skills/purchase-specs/scripts/specs.py': 'scripts/specs.py',
    'working-rules.md': 'working-rules.md',
    'presentation.md': 'presentation.md',
    'scripts/view.py': 'scripts/view.py',
    'skills/purchase-reviews/scripts/reviews.py': 'scripts/reviews.py',
    'scripts/assets/table.js': 'scripts/assets/table.js',
    'scripts/assets/table.css': 'scripts/assets/table.css',
    'scripts/exchange.py': 'scripts/exchange.py',
    'roles/verifier.md': 'roles/verifier.md',
    **{'skills/purchase-specs/roles/' + name + '.md': 'roles/' + name + '.md'
       for name in ('spec-finder', 'unit-checker', 'conflict-reviewer')},
}


PACKAGES['purchase-reviews'] = {
    'skills/purchase-reviews/SKILL.md': 'SKILL.md',
    'skills/purchase-reviews/scripts/reviews.py': 'scripts/reviews.py',
    'skills/purchase-reviews/examples/reviews.json': 'examples/reviews.json',
    'working-rules.md': 'working-rules.md',
    'presentation.md': 'presentation.md',
    'scripts/exchange.py': 'scripts/exchange.py',
    'roles/verifier.md': 'roles/verifier.md',
    **{'skills/purchase-reviews/roles/' + name + '.md': 'roles/' + name + '.md'
       for name in ('ratings-collector', 'owner-researcher', 'forum-researcher',
                    'video-reviewer', 'review-analyst')},
}


PACKAGES['purchase-discovery'] = {
    'scripts/prices.py': 'scripts/prices.py',
    'skills/purchase-discovery/SKILL.md': 'SKILL.md',
    'skills/purchase-discovery/scripts/discovery.py': 'scripts/discovery.py',
    'working-rules.md': 'working-rules.md',
    'presentation.md': 'presentation.md',
    'scripts/exchange.py': 'scripts/exchange.py',
    'roles/verifier.md': 'roles/verifier.md',
    **{'skills/purchase-discovery/roles/' + name + '.md': 'roles/' + name + '.md'
       for name in ('source-scout', 'catalogue-researcher', 'eligibility-checker', 'omission-reviewer')},
}


PACKAGES['purchase-compare'] = {
    'skills/purchase-compare/SKILL.md': 'SKILL.md',
    'skills/purchase-compare/scripts/compare.py': 'scripts/compare.py',
    'skills/purchase-compare/scripts/comparison.js': 'scripts/comparison.js',
    'scripts/prices.py': 'scripts/prices.py',
    'skills/purchase-compare/examples/tents.json': 'examples/tents.json',
    'working-rules.md': 'working-rules.md',
    'presentation.md': 'presentation.md',
    'scripts/view.py': 'scripts/view.py',
    'skills/purchase-reviews/scripts/reviews.py': 'scripts/reviews.py',
    'scripts/assets/table.js': 'scripts/assets/table.js',
    'scripts/assets/table.css': 'scripts/assets/table.css',
    'scripts/exchange.py': 'scripts/exchange.py',
    'roles/verifier.md': 'roles/verifier.md',
    **{'skills/purchase-compare/roles/' + name + '.md': 'roles/' + name + '.md'
       for name in ('criteria-analyst', 'comparison-analyst', 'cut-reviewer')},
}


PACKAGES['research-purchase'] = {
    'scripts/prices.py': 'scripts/prices.py',
    'agents/openai.yaml': 'agents/openai.yaml',
    'SKILL.md': 'SKILL.md',
    'roles/lead.md': 'roles/lead.md',
    'roles/evidence-reviewer.md': 'roles/evidence-reviewer.md',
    'references/standalone.md': 'references/standalone.md',
    'working-rules.md': 'working-rules.md',
    'presentation.md': 'presentation.md',
    'scripts/exchange.py': 'scripts/exchange.py',
    'scripts/view.py': 'scripts/view.py',
    'skills/purchase-reviews/scripts/reviews.py': 'scripts/reviews.py',
    'scripts/assets/table.js': 'scripts/assets/table.js',
    'scripts/assets/table.css': 'scripts/assets/table.css',
}


def build(name, output):
    destination = Path(output).resolve() / name
    if destination.exists():
        raise ValueError('destination exists; choose a fresh output directory')
    if destination == ROOT or ROOT in destination.parents:
        raise ValueError('build outside the source root')
    assets = PACKAGES[name]
    # Validate links against the release layout before creating anything.
    targets = set(assets.values())
    for source, target in assets.items():
        path = ROOT / source
        if ROOT not in path.resolve().parents or Path(target).is_absolute() or '..' in Path(target).parts:
            raise ValueError('asset escapes package roots')
        if not path.is_file() or path.is_symlink():
            raise ValueError('missing or symlink asset: ' + source)
        if path.suffix == '.md':
            for link in re.findall(r'\[[^\]]*\]\(([^)]+)\)', path.read_text()):
                if '://' in link or link.startswith('#'):
                    continue
                resolved = (Path(target).parent / link.split('#')[0]).as_posix()
                if resolved not in targets:
                    raise ValueError('unresolved package link: ' + link)
    for source, target in assets.items():
        path = destination / target
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / source, path)
    return destination

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', choices=PACKAGES)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    print(build(args.name, args.output))
