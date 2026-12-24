import type { BaseLayoutProps } from 'fumadocs-ui/layouts/shared';
import logo from '@/assets/logo.png';
import { aortaDocs, repo } from './shared';

export function baseOptions(): BaseLayoutProps {
  return {
    nav: {
      title: (
        <span className="ao-brand">
          {/* The artwork already spells BEVM, so the name is not repeated as text. */}
          <img src={logo} alt="BEVM" width="370" height="96" decoding="async" />
          <span className="ao-brand-docs">docs</span>
        </span>
      ),
      url: '/',
    },
    themeSwitch: { enabled: false },
    // Both are other sites, so these are ordinary absolute links.
    links: [
      { text: 'Aorta docs', url: aortaDocs, external: true },
      { text: 'GitHub', url: repo, external: true },
    ],
  };
}
