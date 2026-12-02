"use client";

import {
  BarChart3,
  BookOpen,
  Bot,
  LayoutDashboard,
  Menu,
  MessageSquare,
  Phone,
  Play,
  Settings,
  X,
  type LucideIcon,
} from "lucide-react";
import { OrganizationSwitcher, UserButton } from "@clerk/nextjs";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useRef, useState, type ReactNode } from "react";
import { Brand } from "../../components/shared/brand";
import { clerkAppearance } from "../auth/clerk-appearance";

type NavigationItem = {
  href: string;
  icon: LucideIcon;
  label: string;
  comingSoon?: boolean;
};

const navigationGroups: {
  label: string;
  items: NavigationItem[];
}[] = [
  {
    label: "Workspace",
    items: [{ label: "Overview", href: "/dashboard", icon: LayoutDashboard }],
  },
  {
    label: "Build",
    items: [
      { label: "Agents", href: "/dashboard/agents", icon: Bot, comingSoon: true },
      {
        label: "Knowledge",
        href: "/dashboard/knowledge",
        icon: BookOpen,
        comingSoon: true,
      },
      {
        label: "Playground",
        href: "/dashboard/playground",
        icon: Play,
        comingSoon: true,
      },
    ],
  },
  {
    label: "Deploy",
    items: [
      {
        label: "Phone numbers",
        href: "/dashboard/phone-numbers",
        icon: Phone,
        comingSoon: true,
      },
    ],
  },
  {
    label: "Monitor",
    items: [
      {
        label: "Conversations",
        href: "/dashboard/conversations",
        icon: MessageSquare,
        comingSoon: true,
      },
      {
        label: "Analytics",
        href: "/dashboard/analytics",
        icon: BarChart3,
        comingSoon: true,
      },
    ],
  },
];

function isActivePath(pathname: string, href: string) {
  return pathname === href || (href !== "/dashboard" && pathname.startsWith(`${href}/`));
}

function Sidebar({
  pathname,
  collapsed = false,
  onCollapse,
  onClose,
}: {
  pathname: string;
  collapsed?: boolean;
  onCollapse?: () => void;
  onClose?: () => void;
}) {
  return (
    <aside
      className={`dashboard-sidebar${collapsed ? " dashboard-sidebar--collapsed" : ""}`}
    >
      <div className="dashboard-sidebar__top">
        <Link className="brand-link" href="/" aria-label="Baka-chan home">
          <Brand />
        </Link>
        {onClose ? (
          <button
            className="dashboard-icon-button dashboard-sidebar__close"
            type="button"
            onClick={onClose}
            aria-label="Close navigation"
          >
            <X aria-hidden="true" />
          </button>
        ) : (
          <button
            className="dashboard-icon-button dashboard-sidebar__collapse"
            type="button"
            onClick={onCollapse}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
          >
            <Menu aria-hidden="true" />
          </button>
        )}
      </div>

      <div className="dashboard-sidebar__organization">
        <OrganizationSwitcher
          afterSelectOrganizationUrl="/dashboard"
          afterCreateOrganizationUrl="/dashboard"
          appearance={clerkAppearance}
        />
      </div>

      <nav className="dashboard-navigation" aria-label="Workspace navigation">
        {navigationGroups.map((group) => (
          <section className="dashboard-navigation__group" key={group.label}>
            <h2 className="dashboard-navigation__heading">{group.label}</h2>
            {group.items.map(({ href, icon: Icon, label, comingSoon }) => {
              const active = isActivePath(pathname, href);

              return (
                <Link
                  className={`dashboard-navigation__link${active ? " is-active" : ""}`}
                  href={href}
                  key={href}
                  aria-current={active ? "page" : undefined}
                  title={collapsed ? label : undefined}
                  onClick={onClose}
                >
                  <Icon aria-hidden="true" />
                  <span className="dashboard-navigation__label">{label}</span>
                  {comingSoon ? (
                    <span className="dashboard-navigation__soon">Soon</span>
                  ) : null}
                </Link>
              );
            })}
          </section>
        ))}
      </nav>

      <div className="dashboard-sidebar__bottom">
        <Link
          className={`dashboard-navigation__link${
            isActivePath(pathname, "/dashboard/settings") ? " is-active" : ""
          }`}
          href="/dashboard/settings"
          aria-current={
            isActivePath(pathname, "/dashboard/settings") ? "page" : undefined
          }
          title={collapsed ? "Settings" : undefined}
          onClick={onClose}
        >
          <Settings aria-hidden="true" />
          <span className="dashboard-navigation__label">Settings</span>
          <span className="dashboard-navigation__soon">Soon</span>
        </Link>
        <div className="dashboard-sidebar__account">
          <span className="dashboard-sidebar__bottom-label">User account</span>
          <UserButton />
        </div>
      </div>
    </aside>
  );
}

export function DashboardShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const drawerRef = useRef<HTMLDialogElement>(null);
  const [collapsed, setCollapsed] = useState(false);

  function openDrawer() {
    const drawer = drawerRef.current;
    if (drawer && !drawer.open) drawer.showModal();
  }

  function closeDrawer() {
    const drawer = drawerRef.current;
    if (drawer?.open) drawer.close();
  }

  return (
    <div className="dashboard-shell">
      <Sidebar
        pathname={pathname}
        collapsed={collapsed}
        onCollapse={() => setCollapsed((value) => !value)}
      />
      <div className="dashboard-main">
        <header className="dashboard-topbar">
          <button
            className="dashboard-icon-button dashboard-topbar__menu"
            type="button"
            onClick={openDrawer}
            aria-label="Open navigation"
            aria-haspopup="dialog"
            aria-controls="dashboard-drawer"
          >
            <Menu aria-hidden="true" />
          </button>
          <p className="dashboard-topbar__label">Workspace</p>
        </header>
        <main className="dashboard-content" id="main">
          {children}
        </main>
      </div>
      <dialog
        className="dashboard-drawer"
        id="dashboard-drawer"
        ref={drawerRef}
        aria-label="Workspace navigation"
      >
        <Sidebar pathname={pathname} onClose={closeDrawer} />
      </dialog>
    </div>
  );
}
