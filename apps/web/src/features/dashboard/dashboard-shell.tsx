"use client";

import { AnimateIcon } from "@animate-ui/react/icons";
import {
  UserAvatar,
  useClerk,
  useOrganization,
  useOrganizationList,
  useUser,
} from "@clerk/nextjs";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowUpRight } from "lucide-react";
import {
  type AriaAttributes,
  type ComponentType,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { AudioLines } from "@/components/animate-ui/icons/hugeicons/audio-lines";
import { Cancel01 } from "@/components/animate-ui/icons/hugeicons/cancel-01";
import { ChartColumnIncreasing } from "@/components/animate-ui/icons/hugeicons/chart-column-increasing";
import { FileCheck } from "@/components/animate-ui/icons/hugeicons/file-check";
import { FolderOpen } from "@/components/animate-ui/icons/hugeicons/folder-open";
import { Home03 } from "@/components/animate-ui/icons/hugeicons/home-03";
import { Menu01 } from "@/components/animate-ui/icons/hugeicons/menu-01";
import { MessageSquareMore } from "@/components/animate-ui/icons/hugeicons/message-square-more";
import { PanelLeftClose } from "@/components/animate-ui/icons/hugeicons/panel-left-close";
import { PanelLeftOpen } from "@/components/animate-ui/icons/hugeicons/panel-left-open";
import { PhoneCall } from "@/components/animate-ui/icons/hugeicons/phone-call";
import { Settings02 } from "@/components/animate-ui/icons/hugeicons/settings-02";
import { SquareDashedKanban } from "@/components/animate-ui/icons/hugeicons/square-dashed-kanban";
import { UsersRound } from "@/components/animate-ui/icons/hugeicons/users-round";
import { Brand } from "../../components/shared/brand";
import { ThemeToggle } from "../../components/shared/theme-switcher";

type NavigationIcon = ComponentType<{
  "aria-hidden"?: AriaAttributes["aria-hidden"];
  animate?: boolean;
  className?: string;
  size?: number;
}>;
type NavigationItem = {
  label: string;
  href: string;
  icon: NavigationIcon;
  comingSoon?: boolean;
  external?: boolean;
  tooltip?: string;
};

type NavigationGroup = {
  label: string;
  items: NavigationItem[];
};

type Breadcrumb = {
  label: string;
  href?: string;
};

type NavigationTooltip = {
  label: string;
  top: number;
  left: number;
};

const navigationGroups: NavigationGroup[] = [
  {
    label: "Workspace",
    items: [
      { label: "Home", href: "/dashboard", icon: Home03 },
      {
        label: "Live demo",
        href: "/demo/loan-agent",
        icon: AudioLines,
        external: true,
        tooltip: "Demo: AI loan advisor",
      },
    ],
  },
  {
    label: "Build",
    items: [
      { label: "Agents", href: "/dashboard/agents", icon: UsersRound },
      {
        label: "Knowledge base",
        href: "/dashboard/knowledge",
        icon: FolderOpen,
      },
      {
        label: "Playground",
        href: "/dashboard/playground",
        icon: SquareDashedKanban,
      },
    ],
  },
  {
    label: "Deploy",
    items: [
      {
        label: "Phone numbers",
        href: "/dashboard/phone-numbers",
        icon: PhoneCall,
        comingSoon: true,
      },
      {
        label: "Messaging",
        href: "/dashboard/messaging",
        icon: MessageSquareMore,
        comingSoon: true,
      },
    ],
  },
  {
    label: "Monitor",
    items: [
      {
        label: "Conversation logs",
        href: "/dashboard/conversations",
        icon: FileCheck,
      },
      {
        label: "Analytics",
        href: "/dashboard/analytics",
        icon: ChartColumnIncreasing,
      },
    ],
  },
];

const settingsItem: NavigationItem = {
  label: "Settings",
  href: "/dashboard/settings",
  icon: Settings02,
};

function getBreadcrumbs(pathname: string): Breadcrumb[] {
  const home = { label: "Home", href: "/dashboard" };

  if (pathname === "/dashboard") {
    return [{ label: "Home" }];
  }

  if (pathname === "/dashboard/agents/new") {
    return [
      home,
      { label: "Agents", href: "/dashboard/agents" },
      { label: "New agent" },
    ];
  }

  if (pathname.startsWith("/dashboard/agents/")) {
    return [
      home,
      { label: "Agents", href: "/dashboard/agents" },
      { label: "Agent" },
    ];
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
  onTooltipShow,
  onTooltipHide,
  onNavigate,
}: {
  item: NavigationItem;
  pathname: string;
  collapsed: boolean;
  onTooltipShow?: (target: HTMLAnchorElement, item: NavigationItem) => void;
  onTooltipHide?: () => void;
  onNavigate?: () => void;
}) {
  const Icon = item.icon;
  const [focused, setFocused] = useState(false);
  const isActive =
    pathname === item.href ||
    (item.href !== "/dashboard" && pathname.startsWith(`${item.href}/`));

  return (
    <AnimateIcon animateOnHover animateOnTap asChild>
      <Link
        href={item.href}
        target={item.external ? "_blank" : undefined}
        rel={item.external ? "noopener noreferrer" : undefined}
        className={`dashboard-navigation__link${isActive ? " is-active" : ""}`}
        aria-label={
          item.external
            ? collapsed
              ? item.tooltip
              : `${item.label}, opens in a new tab`
            : item.comingSoon
              ? `${item.label}, coming soon`
              : collapsed
                ? item.label
                : undefined
        }
        aria-current={isActive ? "page" : undefined}
        onPointerEnter={(event) => {
          if (event.pointerType !== "touch") {
            onTooltipShow?.(event.currentTarget, item);
          }
        }}
        onPointerLeave={onTooltipHide}
        onFocus={(event) => {
          setFocused(true);
          onTooltipShow?.(event.currentTarget, item);
        }}
        onBlur={() => {
          setFocused(false);
          onTooltipHide?.();
        }}
        onClick={() => {
          onTooltipHide?.();
          onNavigate?.();
        }}
      >
        <Icon
          animate={focused ? true : undefined}
          aria-hidden="true"
          className="dashboard-navigation__icon"
          size={18}
        />
        <span className="dashboard-navigation__label">{item.label}</span>
        {item.comingSoon && (
          <span className="dashboard-navigation__soon" aria-hidden="true">
            Soon
          </span>
        )}
        {item.external && (
          <ArrowUpRight
            className="dashboard-navigation__external"
            aria-hidden="true"
            size={13}
          />
        )}
      </Link>
    </AnimateIcon>
  );
}

function HireMeCard({ onDismiss }: { onDismiss: () => void }) {
  const email = "csyadav0513@gmail.com";

  const subject = "🚀 You're hired. No plot twists.";

  const body = `Hey Chandrashekhar!

Wow. We love what you've built.

No interviews. No endless rounds. No bullshit.
You're exactly who we've been looking for.

Welcome aboard, champ. 🏆

So... when can you start?`;

  const hireUrl = `https://mail.google.com/mail/?${new URLSearchParams({
    view: "cm",
    fs: "1",
    to: email,
    su: subject,
    body,
  }).toString()}`;

  return (
    <aside
      className="dashboard-hire-card"
      aria-label="Work with the developer"
    >
      <picture className="dashboard-hire-card__art">
        <source
          srcSet="/static/start-from-scratch.png"
          media="(prefers-reduced-motion: reduce)"
        />

        <img
          src="https://media1.giphy.com/media/v1.Y2lkPTc5MGI3NjExc3l5M200b2pobDZpeGYzeDdwdDNjbDh6NHdsYXBsaGNrbmJiN3RycyZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/11lxCeKo6cHkJy/giphy.gif"
          alt=""
          width={88}
          height={88}
          className="dashboard-hire-card__image"
          draggable={false}
          loading="lazy"
        />
      </picture>

      <div className="dashboard-hire-card__copy">
        <div className="dashboard-hire-card__heading">
          <span className="dashboard-hire-card__status">
            <span />
            Open to work
          </span>

          <AnimateIcon animateOnHover animateOnTap asChild>
            <button
              type="button"
              className="dashboard-hire-card__dismiss"
              aria-label="Dismiss hire me card"
              onClick={onDismiss}
            >
              <Cancel01 aria-hidden="true" size={14} />
            </button>
          </AnimateIcon>
        </div>

        <h2>Imagine what I could build for you.</h2>

        <p>
          One developer. Too many ideas.
          Currently looking for my next adventure.
        </p>

        <a
          className="dashboard-hire-card__link"
          href={hireUrl}
          target="_blank"
          rel="noopener noreferrer"
        >
          Hire me <span aria-hidden="true">↗</span>
        </a>
      </div>
    </aside>
  );
}

function SidebarAccountControl({ collapsed }: { collapsed: boolean }) {
  const { user, isLoaded: userLoaded } = useUser();
  const { organization, isLoaded: organizationLoaded } = useOrganization();
  const {
    isLoaded: organizationsLoaded,
    setActive,
    userMemberships,
  } = useOrganizationList({ userMemberships: { infinite: true } });
  const clerk = useClerk();
  const [isOpen, setIsOpen] = useState(false);
  const [pendingAction, setPendingAction] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const controlRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const optionsId = useId();
  const userName =
    user?.fullName?.trim() ||
    user?.username ||
    user?.primaryEmailAddress?.emailAddress ||
    "Account";
  const organizationName =
    organization?.name ??
    (organizationLoaded ? "No active organization" : "Loading organization…");

  useEffect(() => {
    if (!isOpen) return;

    function handlePointerDown(event: PointerEvent) {
      if (
        event.target instanceof Node &&
        !controlRef.current?.contains(event.target)
      ) {
        setIsOpen(false);
      }
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setIsOpen(false);
        triggerRef.current?.focus();
      }
    }

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  async function switchOrganization(organizationId: string) {
    if (!organizationsLoaded || !setActive) return;
    if (organization?.id === organizationId) {
      setIsOpen(false);
      return;
    }

    setActionError(null);
    setPendingAction(organizationId);
    try {
      await setActive({ organization: organizationId });
      setIsOpen(false);
    } catch {
      setActionError("Could not switch workspaces. Please try again.");
    } finally {
      setPendingAction(null);
    }
  }

  async function loadMoreOrganizations() {
    if (!userMemberships.hasNextPage || pendingAction) return;
    setActionError(null);
    setPendingAction("load-more");
    try {
      await userMemberships.fetchNext();
    } catch {
      setActionError("Could not load more workspaces. Please try again.");
    } finally {
      setPendingAction(null);
    }
  }

  async function signOut() {
    setActionError(null);
    setPendingAction("sign-out");
    try {
      await clerk.signOut({ redirectUrl: "/sign-in" });
    } catch {
      setActionError("Could not sign out. Please try again.");
      setPendingAction(null);
    }
  }

  function openUserProfile() {
    setIsOpen(false);
    clerk.openUserProfile();
  }

  function openOrganizationProfile() {
    setIsOpen(false);
    clerk.openOrganizationProfile();
  }

  function openCreateOrganization() {
    setIsOpen(false);
    clerk.openCreateOrganization();
  }

  return (
    <div
      className={`dashboard-account-control${collapsed ? " dashboard-account-control--collapsed" : ""}`}
      data-sidebar-interactive
      ref={controlRef}
    >
      <button
        aria-controls={isOpen ? optionsId : undefined}
        aria-expanded={isOpen}
        aria-label={`Account and workspace options for ${userName} in ${organizationName}`}
        className="dashboard-account-control__trigger"
        onClick={() => {
          setActionError(null);
          setIsOpen((open) => !open);
        }}
        ref={triggerRef}
        type="button"
      >
        <span className="dashboard-account-control__avatar">
          {userLoaded && user ? <UserAvatar rounded /> : null}
        </span>
        <span className="dashboard-account-control__identity">
          <span className="dashboard-account-control__user-name">
            {userName}
          </span>
          <span
            className="dashboard-account-control__organization-name"
            title={organizationName}
          >
            {organizationName}
          </span>
        </span>
        <span
          className="dashboard-account-control__chevron"
          aria-hidden="true"
        />
      </button>
      {isOpen && (
        <div
          aria-label="Account and workspace options"
          className="dashboard-account-popover"
          id={optionsId}
          role="region"
        >
          {actionError && (
            <p className="dashboard-account-popover__error" role="alert">
              {actionError}
            </p>
          )}
          <section
            className="dashboard-account-popover__section"
            aria-labelledby={`${optionsId}-workspaces`}
            aria-busy={pendingAction === "load-more"}
          >
            <h2
              className="dashboard-account-popover__heading"
              id={`${optionsId}-workspaces`}
            >
              Switch workspace
            </h2>
            {!organizationsLoaded ? (
              <p className="dashboard-account-popover__message">
                Loading workspaces…
              </p>
            ) : (
              <>
                {userMemberships.data?.map((membership) => {
                  const isActive =
                    membership.organization.id === organization?.id;
                  return (
                    <button
                      aria-pressed={isActive}
                      className={`dashboard-account-popover__workspace${isActive ? " is-active" : ""}`}
                      disabled={pendingAction !== null}
                      key={membership.id}
                      onClick={() =>
                        void switchOrganization(membership.organization.id)
                      }
                      title={membership.organization.name}
                      type="button"
                    >
                      <span>{membership.organization.name}</span>
                      <span aria-hidden="true">{isActive ? "✓" : ""}</span>
                    </button>
                  );
                })}
                {userMemberships.hasNextPage && (
                  <button
                    className="dashboard-account-popover__load-more"
                    disabled={pendingAction !== null}
                    onClick={() => void loadMoreOrganizations()}
                    type="button"
                  >
                    {pendingAction === "load-more"
                      ? "Loading…"
                      : "Load more workspaces"}
                  </button>
                )}
              </>
            )}
          </section>
          <div className="dashboard-account-popover__divider" />
          <button
            className="dashboard-account-popover__action"
            disabled={pendingAction !== null}
            onClick={openOrganizationProfile}
            type="button"
          >
            Manage organization
          </button>
          <button
            className="dashboard-account-popover__action"
            disabled={pendingAction !== null}
            onClick={openCreateOrganization}
            type="button"
          >
            Create organization
          </button>
          <button
            className="dashboard-account-popover__action"
            disabled={pendingAction !== null}
            onClick={openUserProfile}
            type="button"
          >
            Manage profile
          </button>
          <div className="dashboard-account-popover__divider" />
          <button
            className="dashboard-account-popover__action dashboard-account-popover__sign-out"
            disabled={pendingAction !== null}
            onClick={() => void signOut()}
            type="button"
          >
            {pendingAction === "sign-out" ? "Signing out…" : "Sign out"}
          </button>
        </div>
      )}
    </div>
  );
}

function Sidebar({
  pathname,
  collapsed,
  showHireMe,
  onDismissHireMe,
  onToggleCollapse,
  onClose,
}: {
  pathname: string;
  collapsed: boolean;
  showHireMe: boolean;
  onDismissHireMe: () => void;
  onToggleCollapse?: () => void;
  onClose?: () => void;
}) {
  const isMobile = Boolean(onClose);
  const [tooltip, setTooltip] = useState<NavigationTooltip | null>(null);
  const [controlFocused, setControlFocused] = useState(false);

  function showTooltip(target: HTMLAnchorElement, item: NavigationItem) {
    if (!collapsed || isMobile) return;
    const bounds = target.getBoundingClientRect();
    setTooltip({
      label: item.comingSoon
        ? `${item.label} - Coming soon`
        : (item.tooltip ?? item.label),
      top: bounds.top + bounds.height / 2,
      left: bounds.right + 8,
    });
  }

  function hideTooltip() {
    setTooltip(null);
  }

  function expandFromEmptyRail(event: ReactMouseEvent<HTMLDivElement>) {
    if (isMobile || !collapsed || !onToggleCollapse) return;
    if (
      event.target instanceof Element &&
      event.target.closest("a, button, [data-sidebar-interactive]")
    ) {
      return;
    }
    onToggleCollapse();
  }

  return (
    <div
      className={`dashboard-sidebar${collapsed ? " dashboard-sidebar--collapsed" : ""}`}
      onClick={expandFromEmptyRail}
    >
      <div className="dashboard-sidebar__top">
        {collapsed ? (
          <AnimateIcon animateOnHover animateOnTap asChild>
            <button
              type="button"
              className="dashboard-sidebar__expand-control"
              aria-label="Expand sidebar"
              aria-expanded="false"
              title="Expand sidebar"
              onClick={onToggleCollapse}
              onFocus={() => setControlFocused(true)}
              onBlur={() => setControlFocused(false)}
            >
              <span className="dashboard-sidebar__expand-logo">
                <Brand />
              </span>
              <PanelLeftOpen
                animate={controlFocused ? true : undefined}
                aria-hidden="true"
                className="dashboard-sidebar__expand-icon"
                size={18}
              />
            </button>
          </AnimateIcon>
        ) : (
          <>
            <Link
              href="/dashboard"
              className="dashboard-brand"
              aria-label="Baka-chan home"
              onClick={onClose}
            >
              <Brand />
            </Link>
            {isMobile ? (
              <AnimateIcon animateOnHover animateOnTap asChild>
                <button
                  type="button"
                  className="dashboard-sidebar__icon-button dashboard-sidebar__close"
                  aria-label="Close navigation"
                  onClick={onClose}
                  onFocus={() => setControlFocused(true)}
                  onBlur={() => setControlFocused(false)}
                >
                  <Cancel01
                    animate={controlFocused ? true : undefined}
                    aria-hidden="true"
                    size={18}
                  />
                </button>
              </AnimateIcon>
            ) : (
              <AnimateIcon animateOnHover animateOnTap asChild>
                <button
                  type="button"
                  className="dashboard-sidebar__icon-button dashboard-sidebar__collapse"
                  aria-label="Collapse sidebar"
                  aria-expanded="true"
                  title="Collapse sidebar"
                  onClick={onToggleCollapse}
                  onFocus={() => setControlFocused(true)}
                  onBlur={() => setControlFocused(false)}
                >
                  <PanelLeftClose
                    animate={controlFocused ? true : undefined}
                    aria-hidden="true"
                    size={18}
                  />
                </button>
              </AnimateIcon>
            )}
          </>
        )}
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
                  onTooltipShow={showTooltip}
                  onTooltipHide={hideTooltip}
                  onNavigate={onClose}
                />
              ))}
            </div>
          </section>
        ))}
      </nav>

      <div className="dashboard-sidebar__bottom">
        {!collapsed && showHireMe && <HireMeCard onDismiss={onDismissHireMe} />}
        <NavigationLink
          item={settingsItem}
          pathname={pathname}
          collapsed={collapsed}
          onTooltipShow={showTooltip}
          onTooltipHide={hideTooltip}
          onNavigate={onClose}
        />
        <SidebarAccountControl collapsed={collapsed} />
      </div>
      {collapsed && tooltip && (
        <div
          className="dashboard-navigation-tooltip"
          style={{ left: tooltip.left, top: tooltip.top }}
          aria-hidden="true"
        >
          {tooltip.label}
        </div>
      )}
    </div>
  );
}

export function DashboardShell({
  children,
  initialCollapsed,
  initialHireMeDismissed,
}: {
  children: ReactNode;
  initialCollapsed: boolean;
  initialHireMeDismissed: boolean;
}) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(initialCollapsed);
  const drawerRef = useRef<HTMLDialogElement>(null);
  const drawerTriggerRef = useRef<HTMLButtonElement>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [menuFocused, setMenuFocused] = useState(false);
  const [hireMeDismissed, setHireMeDismissed] = useState(
    initialHireMeDismissed,
  );
  const breadcrumbs = getBreadcrumbs(pathname);

  useEffect(() => {
    if (!drawerOpen) return;
    drawerRef.current
      ?.querySelector<HTMLButtonElement>(".dashboard-sidebar__close")
      ?.focus();
  }, [drawerOpen]);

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

  function dismissHireMeCard() {
    setHireMeDismissed(true);
    const secure = window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `baka-dashboard-hire-me-dismissed=true; Path=/dashboard; Max-Age=31536000; SameSite=Lax${secure}`;
  }

  function openDrawer() {
    const drawer = drawerRef.current;
    if (!drawer || drawer.open) return;
    drawer.showModal();
    setDrawerOpen(true);
  }

  function closeDrawer() {
    if (drawerRef.current?.open) drawerRef.current.close();
  }

  function handleDrawerClose() {
    setDrawerOpen(false);
    drawerTriggerRef.current?.focus();
  }

  return (
    <div className="dashboard-shell">
      <aside
        className="dashboard-desktop-sidebar"
        aria-label="Dashboard sidebar"
      >
        <Sidebar
          pathname={pathname}
          collapsed={collapsed}
          showHireMe={!hireMeDismissed}
          onDismissHireMe={dismissHireMeCard}
          onToggleCollapse={toggleSidebar}
        />
      </aside>

      <dialog
        ref={drawerRef}
        id="dashboard-drawer"
        className="dashboard-drawer"
        aria-label="Dashboard navigation"
        onClose={handleDrawerClose}
        onClick={(event) => {
          if (event.target === event.currentTarget) closeDrawer();
        }}
      >
        {drawerOpen && (
          <Sidebar
            pathname={pathname}
            collapsed={false}
            showHireMe={!hireMeDismissed}
            onDismissHireMe={dismissHireMeCard}
            onClose={closeDrawer}
          />
        )}
      </dialog>

      <div className="dashboard-main">
        <header className="dashboard-topbar">
          <AnimateIcon animateOnHover animateOnTap asChild>
            <button
              ref={drawerTriggerRef}
              type="button"
              className="dashboard-topbar__menu"
              aria-label="Open navigation"
              aria-haspopup="dialog"
              aria-controls="dashboard-drawer"
              aria-expanded={drawerOpen}
              onClick={openDrawer}
              onFocus={() => setMenuFocused(true)}
              onBlur={() => setMenuFocused(false)}
            >
              <Menu01
                animate={menuFocused ? true : undefined}
                aria-hidden="true"
                size={18}
              />
            </button>
          </AnimateIcon>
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
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="currentColor">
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
