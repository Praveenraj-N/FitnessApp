"use client";

import { useQueryClient } from "@tanstack/react-query";
import { LogOut, Monitor, Moon, Plus, Settings, Shield, Sun } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useTheme } from "next-themes";
import { useState, type ReactNode } from "react";
import { toast } from "sonner";

import { Logo } from "@/components/brand/logo";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { mobileTabs, navSections, primaryNav, quickAddActions, type NavItem } from "@/config/navigation";
import { api, errorMessage, type Schemas, unwrap } from "@/lib/api/client";
import { cn } from "@/lib/utils";

import { NotificationBell } from "./notification-bell";
import { VerifyEmailBanner } from "./verify-email-banner";

function isActive(pathname: string, href: string): boolean {
  if (href === "/nutrition" || href === "/dashboard") return pathname === href;
  return pathname === href || pathname.startsWith(`${href}/`);
}

function SidebarLink({ item, pathname }: { item: NavItem; pathname: string }) {
  const active = isActive(pathname, item.href);
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex h-8 items-center gap-3 rounded-md px-2.5 text-[0.95rem] transition-colors",
        active
          ? "bg-sidebar-accent font-semibold text-sidebar-accent-foreground"
          : "text-muted-foreground hover:bg-muted hover:text-foreground",
      )}
    >
      <Icon className="size-4 shrink-0" aria-hidden />
      {item.label}
    </Link>
  );
}

function initials(name: string | null | undefined, email: string): string {
  const source = name?.trim() || email;
  return source
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

function AccountMenu({ user, compact }: { user: Schemas["UserOut"]; compact?: boolean }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { theme, setTheme } = useTheme();
  const isAdmin = user.role === "admin" || user.role === "super_admin";

  async function logOut() {
    try {
      await unwrap(api.POST("/api/v1/auth/logout"));
    } catch (error) {
      toast.error(errorMessage(error));
      return;
    }
    queryClient.clear();
    router.replace("/login");
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className={cn(
          "flex items-center gap-2.5 rounded-lg text-left outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50",
          compact ? "p-1" : "w-full p-2",
        )}
        aria-label="Account menu"
      >
        <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-leaf text-sm font-semibold text-primary-foreground">
          {initials(user.name, user.email)}
        </span>
        {!compact && (
          <span className="grid min-w-0">
            <span className="truncate text-sm font-semibold">{user.name ?? "Your account"}</span>
            <span className="truncate text-xs text-muted-foreground">{user.email}</span>
          </span>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" side={compact ? "bottom" : "top"} className="w-60">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="truncate">{user.email}</DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem onClick={() => router.push("/settings/profile")}>
          <Settings aria-hidden /> Settings
        </DropdownMenuItem>
        {isAdmin && (
          <DropdownMenuItem onClick={() => router.push("/admin")}>
            <Shield aria-hidden /> Admin
          </DropdownMenuItem>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuLabel>Appearance</DropdownMenuLabel>
          {(
            [
              ["light", "Light", Sun],
              ["dark", "Dark", Moon],
              ["system", "Match device", Monitor],
            ] as const
          ).map(([value, label, Icon]) => (
            <DropdownMenuItem key={value} onClick={() => setTheme(value)} aria-checked={theme === value}>
              <Icon aria-hidden /> {label}
              {theme === value && <span className="ml-auto text-xs text-muted-foreground">On</span>}
            </DropdownMenuItem>
          ))}
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem onClick={logOut}>
          <LogOut aria-hidden /> Log out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function QuickAddSheet({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const router = useRouter();
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="bottom" className="rounded-t-2xl pb-[max(1rem,env(safe-area-inset-bottom))]">
        <SheetHeader>
          <SheetTitle className="font-heading text-2xl">Add to today</SheetTitle>
          <SheetDescription>Log a meal, a workout or a weigh-in.</SheetDescription>
        </SheetHeader>
        <ul className="grid gap-1 px-4">
          {quickAddActions.map((action) => (
            <li key={action.href}>
              <button
                type="button"
                onClick={() => {
                  onOpenChange(false);
                  router.push(action.href);
                }}
                className="flex w-full items-center gap-3 rounded-lg px-2 py-3 text-left hover:bg-muted"
              >
                <span className="flex size-10 items-center justify-center rounded-full bg-accent text-accent-foreground">
                  <action.icon className="size-5" aria-hidden />
                </span>
                <span className="grid">
                  <span className="font-semibold">{action.label}</span>
                  <span className="text-sm text-muted-foreground">{action.hint}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </SheetContent>
    </Sheet>
  );
}

export function AppShell({ user, children }: { user: Schemas["UserOut"]; children: ReactNode }) {
  const pathname = usePathname();
  const [quickAddOpen, setQuickAddOpen] = useState(false);

  return (
    <div className="flex min-h-dvh">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>

      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col border-r bg-sidebar md:flex">
        <div className="flex items-center justify-between px-4 pt-4 pb-3">
          <Logo href="/dashboard" />
          <NotificationBell />
        </div>
        <nav aria-label="Main" className="flex-1 overflow-y-auto px-3 pb-4">
          <SidebarLink item={primaryNav} pathname={pathname} />
          {navSections.map((section) => (
            <div key={section.label} className="mt-4">
              <p className="px-2.5 pb-1 text-xs font-semibold text-muted-foreground">{section.label}</p>
              <div className="grid gap-0.5">
                {section.items.map((item) => (
                  <SidebarLink key={item.href} item={item} pathname={pathname} />
                ))}
              </div>
            </div>
          ))}
        </nav>
        <div className="border-t p-2">
          <AccountMenu user={user} />
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b bg-background/90 px-4 backdrop-blur md:hidden">
          <Logo href="/dashboard" />
          <div className="flex items-center gap-1">
            <NotificationBell />
            <AccountMenu user={user} compact />
          </div>
        </header>

        {!user.email_verified && <VerifyEmailBanner />}

        <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-4 pt-6 pb-28 md:px-8 md:pt-10 md:pb-12">
          {children}
        </main>
      </div>

      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-40 border-t bg-surface pb-[env(safe-area-inset-bottom)] md:hidden"
      >
        <ul className="grid h-16 grid-cols-5 items-center">
          {mobileTabs.slice(0, 2).map((tab) => (
            <MobileTab key={tab.href} tab={tab} pathname={pathname} />
          ))}
          <li className="flex justify-center">
            <button
              type="button"
              onClick={() => setQuickAddOpen(true)}
              aria-label="Add food, workout or weight"
              className="flex size-12 -translate-y-3 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <Plus className="size-6" aria-hidden />
            </button>
          </li>
          {mobileTabs.slice(2).map((tab) => (
            <MobileTab key={tab.href} tab={tab} pathname={pathname} />
          ))}
        </ul>
      </nav>
      <QuickAddSheet open={quickAddOpen} onOpenChange={setQuickAddOpen} />
    </div>
  );
}

function MobileTab({ tab, pathname }: { tab: NavItem; pathname: string }) {
  // A tab stays highlighted anywhere in its section (e.g. Train on a live workout page).
  const section = `/${tab.href.split("/")[1]}`;
  const active = isActive(pathname, tab.href) || (tab.href !== "/dashboard" && pathname.startsWith(section));
  const Icon = tab.icon;
  return (
    <li>
      <Link
        href={tab.href}
        aria-current={active ? "page" : undefined}
        className={cn(
          "flex h-16 flex-col items-center justify-center gap-0.5 text-xs",
          active ? "font-semibold text-primary" : "text-muted-foreground",
        )}
      >
        <Icon className="size-5" aria-hidden />
        {tab.label}
      </Link>
    </li>
  );
}
