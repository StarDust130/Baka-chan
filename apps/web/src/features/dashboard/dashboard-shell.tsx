"use client";

import {
  BarChart3,
  BookOpen,
  House,
  MessageCircle,
  Menu,
  Mic,
  MessageSquareText,
  Phone,
  Play,
  Settings,
  UsersRound,
  X,
} from "lucide-react";
import { OrganizationSwitcher, UserButton } from "@clerk/nextjs";
import { usePathname } from "next/navigation";
import Link from "next/link";
import { useRef, useState, type ReactNode } from "react";
import { Brand } from "../../components/shared/brand";
import { ThemeToggle } from "../../components/shared/theme-switcher";

type NavigationItem = {
  label: string;
  href: string;
  icon: typeof House;
};

type NavigationGroup = {
  label: string;
  items: NavigationItem[];
};

type Breadcrumb = {
  label: string;
  href?: string;
};

const navigationGroups: NavigationGroup[] = [
  {
    label: "Workspace",
    items: [
      { label: "Home", href: "/dashboard", icon: House },
      { label: "Live demo", href: "/dashboard/demo", icon: Mic },
    ],
  },
  {
    label: "Build",
    items: [
      { label: "Agents", href: "/dashboard/agents", icon: UsersRound },
      { label: "Knowledge base", href: "/dashboard/knowledge", icon: BookOpen },
      { label: "Playground", href: "/dashboard/playground", icon: Play },
    ],
  },
  {
    label: "Deploy",
    items: [
      { label: "Phone numbers", href: "/dashboard/phone-numbers", icon: Phone },
      { label: "Messaging", href: "/dashboard/messaging", icon: MessageCircle },
    ],
  },
  {
    label: "Monitor",
    items: [
      {
        label: "Conversations",
        href: "/dashboard/conversations",
        icon: MessageSquareText,
      },
      { label: "Analytics", href: "/dashboard/analytics", icon: BarChart3 },
    ],
  },
];

const settingsItem: NavigationItem = {
  label: "Settings",
  href: "/dashboard/settings",
  icon: Settings,
};

function getBreadcrumbs(pathname: string): Breadcrumb[] {
  const home = { label: "Home", href: "/dashboard" };

  if (pathname === "/dashboard") {
    return [{ label: "Home" }];
  }

  if (pathname === "/dashboard/agents/new") {
    return [home, { label: "Agents", href: "/dashboard/agents" }, { label: "New agent" }];
  }

  if (pathname.startsWith("/dashboard/agents/")) {
    return [home, { label: "Agents", href: "/dashboard/agents" }, { label: "Agent" }];
  }

  const item = navigationGroups
    .flatMap((group) => group.items)
    .concat(settingsItem)
    .find((navigationItem) => navigationItem.href === pathname);

  return item ? [home, { label: item.label }] : [home];
}

function NavigationLink({
  item,
  pathname,
  collapsed,
  onNavigate,
}: {
  item: NavigationItem;
  pathname: string;
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  const Icon = item.icon;
  const isActive =
    pathname === item.href ||
    (item.href !== "/dashboard" && pathname.startsWith(`${item.href}/`));

  return (
    <Link
      href={item.href}
      className={`dashboard-navigation__link${isActive ? " is-active" : ""}`}
      aria-label={collapsed ? item.label : undefined}
      aria-current={isActive ? "page" : undefined}
      title={collapsed ? item.label : undefined}
      onClick={onNavigate}
    >
      <Icon aria-hidden="true" size={18} strokeWidth={1.8} />
      <span className="dashboard-navigation__label">{item.label}</span>
    </Link>
  );
}

function Sidebar({
  pathname,
  collapsed,
  onToggleCollapse,
  onClose,
}: {
  pathname: string;
  collapsed: boolean;
  onToggleCollapse?: () => void;
  onClose?: () => void;
}) {
  const isMobile = Boolean(onClose);

  return (
    <div
      className={`dashboard-sidebar${collapsed ? " dashboard-sidebar--collapsed" : ""}`}
    >
      <div className="dashboard-sidebar__top">
        <Link
          href="/dashboard"
          className="dashboard-brand"
          aria-label="Baka-chan home"
          onClick={onClose}
        >
          <Brand />
        </Link>
        {isMobile ? (
          <button
            type="button"
            className="dashboard-sidebar__icon-button dashboard-sidebar__close"
            aria-label="Close navigation"
            onClick={onClose}
          >
            <X aria-hidden="true" size={18} />
          </button>
        ) : (
          <button
            type="button"
            className="dashboard-sidebar__icon-button dashboard-sidebar__collapse"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={onToggleCollapse}
          >
            <Menu aria-hidden="true" size={18} />
          </button>
        )}
      </div>

      <div className="dashboard-sidebar__organization">
        <OrganizationSwitcher
          hidePersonal
          afterCreateOrganizationUrl="/dashboard"
          afterSelectOrganizationUrl="/dashboard"
          afterSelectPersonalUrl="/dashboard"
        />
      </div>

      <nav className="dashboard-navigation" aria-label="Dashboard navigation">
        {navigationGroups.map((group) => (
          <section className="dashboard-navigation__group" key={group.label}>
            <h2 className="dashboard-navigation__heading">{group.label}</h2>
            <div className="dashboard-navigation__items">
              {group.items.map((item) => (
                <NavigationLink
                  key={item.href}
                  item={item}
                  pathname={pathname}
                  collapsed={collapsed}
                  onNavigate={onClose}
                />
              ))}
            </div>
          </section>
        ))}
      </nav>

      <div className="dashboard-sidebar__bottom">
        <NavigationLink
          item={settingsItem}
          pathname={pathname}
          collapsed={collapsed}
          onNavigate={onClose}
        />
        <div className="dashboard-sidebar__account">
          <span className="dashboard-sidebar__bottom-label">Account</span>
          <UserButton />
        </div>
      </div>
    </div>
  );
}

export function DashboardShell({
  children,
  initialCollapsed,
}: {
  children: ReactNode;
  initialCollapsed: boolean;
}) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(initialCollapsed);
  const drawerRef = useRef<HTMLDialogElement>(null);
  const breadcrumbs = getBreadcrumbs(pathname);

  function persistSidebarPreference(nextCollapsed: boolean) {
    const preference = nextCollapsed ? "collapsed" : "expanded";
    const secure = window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `baka-dashboard-sidebar=${preference}; Path=/dashboard; Max-Age=31536000; SameSite=Lax${secure}`;
  }

  function toggleSidebar() {
    const next = !collapsed;
    setCollapsed(next);
    persistSidebarPreference(next);
  }

  function openDrawer() {
    drawerRef.current?.showModal();
  }

  function closeDrawer() {
    drawerRef.current?.close();
  }

  return (
    <div className="dashboard-shell">
      <aside className="dashboard-desktop-sidebar" aria-label="Dashboard sidebar">
        <Sidebar
          pathname={pathname}
          collapsed={collapsed}
          onToggleCollapse={toggleSidebar}
        />
      </aside>

      <dialog
        ref={drawerRef}
        className="dashboard-drawer"
        aria-label="Dashboard navigation"
        onClick={(event) => {
          if (event.target === event.currentTarget) closeDrawer();
        }}
      >
        <Sidebar pathname={pathname} collapsed={false} onClose={closeDrawer} />
      </dialog>

      <div className="dashboard-main">
        <header className="dashboard-topbar">
          <button
            type="button"
            className="dashboard-topbar__menu"
            aria-label="Open navigation"
            aria-haspopup="dialog"
            onClick={openDrawer}
          >
            <Menu aria-hidden="true" size={18} />
          </button>
          <nav aria-label="Breadcrumb">
            <ol className="dashboard-breadcrumbs">
              {breadcrumbs.map((breadcrumb, index) => {
                const isCurrent = index === breadcrumbs.length - 1;
                return (
                  <li key={`${breadcrumb.label}-${index}`}>
                    {isCurrent ? (
                      <span aria-current="page">{breadcrumb.label}</span>
                    ) : (
                      <Link href={breadcrumb.href ?? "/dashboard"}>
                        {breadcrumb.label}
                      </Link>
                    )}
                  </li>
                );
              })}
            </ol>
          </nav>
          <div className="dashboard-topbar__actions">
            <ThemeToggle />
            <a
              className="dashboard-topbar__github"
              href="https://github.com/StarDust130/Baka-chan"
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Baka-chan on GitHub (opens in a new tab)"
              title="View Baka-chan on GitHub"
            >
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                fill="currentColor"
              >
                <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.85 10.91.57.1.78-.25.78-.55v-2.15c-3.19.69-3.86-1.35-3.86-1.35-.52-1.32-1.27-1.67-1.27-1.67-1.04-.71.08-.7.08-.7 1.15.08 1.76 1.18 1.76 1.18 1.02 1.75 2.67 1.24 3.32.95.1-.74.4-1.24.73-1.53-2.55-.29-5.24-1.28-5.24-5.69 0-1.26.45-2.28 1.18-3.08-.12-.29-.51-1.46.11-3.04 0 0 .96-.31 3.15 1.18a10.96 10.96 0 0 1 5.74 0c2.19-1.49 3.15-1.18 3.15-1.18.62 1.58.23 2.75.11 3.04.74.8 1.18 1.82 1.18 3.08 0 4.42-2.69 5.39-5.26 5.67.41.37.78 1.09.78 2.2v3.27c0 .3.21.66.79.55A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z" />
              </svg>
            </a>
          </div>
        </header>
        <main className="dashboard-main__content">{children}</main>
      </div>
    </div>
  );
}
