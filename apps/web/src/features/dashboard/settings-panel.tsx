"use client";

import { useClerk, useOrganization, useUser } from "@clerk/nextjs";
import Image from "next/image";
import { useState } from "react";
import { AudioLines } from "@/components/animate-ui/icons/hugeicons/audio-lines";
import { ChartColumnIncreasing } from "@/components/animate-ui/icons/hugeicons/chart-column-increasing";
import { MessageSquareMore } from "@/components/animate-ui/icons/hugeicons/message-square-more";
import { ThemeSwitcher } from "../../components/shared/theme-switcher";

function initials(value: string | null | undefined) {
  const words = (value ?? "").trim().split(/\s+/).filter(Boolean).slice(0, 2);
  const letters = words.map((word) => word[0]?.toUpperCase() ?? "").join("");
  return letters || "?";
}

function AvatarImage({
  src,
  name,
  className,
}: {
  src?: string | null;
  name?: string | null;
  className: string;
}) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const image = Boolean(src) && failedSrc !== src;

  return (
    <span className={className} aria-hidden="true">
      {image ? (
        <Image
          alt=""
          height={32}
          onError={() => setFailedSrc(src ?? null)}
          src={src ?? ""}
          unoptimized
          width={32}
        />
      ) : (
        <span className="dashboard-settings__avatar-fallback">
          {initials(name)}
        </span>
      )}
    </span>
  );
}

const futurePreferences = [
  {
    title: "Voice & agent defaults",
    description: "Choose default voice, language and model for new agents.",
    Icon: AudioLines,
  },
  {
    title: "Channels & integrations",
    description: "Configure supported phone and messaging connections.",
    Icon: MessageSquareMore,
  },
  {
    title: "Workspace notifications",
    description: "Choose which agent and workspace updates matter to you.",
    Icon: ChartColumnIncreasing,
  },
];

export function SettingsPanel() {
  const { user, isLoaded: userLoaded } = useUser();
  const { organization, isLoaded: organizationLoaded } = useOrganization();
  const clerk = useClerk();

  const userName = user?.fullName?.trim() || user?.username || "Your account";
  const primaryEmail = user?.primaryEmailAddress?.emailAddress;
  const organizationName =
    organization?.name ??
    (organizationLoaded ? "No active organization" : "Loading workspace…");
  const organizationSlug = organization?.slug
    ? `@${organization.slug}`
    : organizationLoaded
      ? "Organization workspace"
      : "Loading workspace…";

  return (
    <div className="dashboard-content dashboard-settings">
      <div className="dashboard-settings__inner">
        <header className="dashboard-settings__header">
          <p className="dashboard-settings__eyebrow">Workspace preferences</p>
          <h1>Settings</h1>
          <p>Manage your profile, organization and experience.</p>
        </header>

        <div className="dashboard-settings__overview">
          <section
            className="dashboard-settings__card"
            aria-labelledby="dashboard-settings-account"
          >
            <div className="dashboard-settings__section-heading">
              <div>
                <h2 id="dashboard-settings-account">Account</h2>
                <p>Your profile is managed securely through Clerk.</p>
              </div>
              <span className="dashboard-settings__source">Clerk</span>
            </div>

            <div className="dashboard-settings__identity">
              <AvatarImage
                className="dashboard-settings__avatar"
                name={user?.fullName ?? user?.username}
                src={userLoaded ? user?.imageUrl : null}
              />
              <div className="dashboard-settings__identity-copy">
                <h3>{userLoaded ? userName : "Loading profile…"}</h3>
                <p>
                  {userLoaded
                    ? (primaryEmail ?? "No primary email on this account")
                    : "Fetching your account details"}
                </p>
              </div>
            </div>

            {user?.username && (
              <dl className="dashboard-settings__detail">
                <div>
                  <dt>Username</dt>
                  <dd>@{user.username}</dd>
                </div>
              </dl>
            )}

            <button
              className="dashboard-settings__button"
              type="button"
              disabled={!userLoaded || !user}
              onClick={() => clerk.openUserProfile()}
            >
              Manage profile
            </button>
          </section>

          <section
            className="dashboard-settings__card"
            aria-labelledby="dashboard-settings-workspace"
          >
            <div className="dashboard-settings__section-heading">
              <div>
                <h2 id="dashboard-settings-workspace">Organization</h2>
                <p>Your active Clerk workspace.</p>
              </div>
            </div>

            <div className="dashboard-settings__identity">
              <AvatarImage
                className="dashboard-settings__organization-avatar"
                name={organization?.name}
                src={
                  organizationLoaded && organization?.hasImage
                    ? organization.imageUrl
                    : null
                }
              />
              <div className="dashboard-settings__identity-copy">
                <h3>{organizationName}</h3>
                <p>{organizationSlug}</p>
              </div>
            </div>

            <p className="dashboard-settings__organization-note">
              Organization membership and access are managed by Clerk.
            </p>

            <button
              className="dashboard-settings__button"
              type="button"
              disabled={!organizationLoaded || !organization}
              onClick={() => clerk.openOrganizationProfile()}
            >
              Manage organization
            </button>
          </section>
        </div>

        <section
          className="dashboard-settings__appearance"
          aria-labelledby="dashboard-settings-appearance"
        >
          <div className="dashboard-settings__section-heading">
            <div>
              <h2 id="dashboard-settings-appearance">Appearance</h2>
              <p>Choose light, dark or follow your device preference.</p>
            </div>
          </div>
          <ThemeSwitcher />
        </section>

        <section
          className="dashboard-settings__future"
          aria-labelledby="dashboard-settings-future"
        >
          <div className="dashboard-settings__future-heading">
            <div>
              <h2 id="dashboard-settings-future">More workspace controls</h2>
              <p>
                Thoughtful defaults for your voice AI workflow are on the way.
              </p>
            </div>
          </div>
          <div className="dashboard-settings__future-grid">
            {futurePreferences.map(({ title, description, Icon }) => (
              <article className="dashboard-settings__future-item" key={title}>
                <span className="dashboard-settings__future-icon">
                  <Icon aria-hidden="true" animate={false} size={19} />
                </span>
                <div className="dashboard-settings__future-copy">
                  <div className="dashboard-settings__future-title">
                    <h3>{title}</h3>
                    <span>Soon</span>
                  </div>
                  <p>{description}</p>
                </div>
              </article>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
