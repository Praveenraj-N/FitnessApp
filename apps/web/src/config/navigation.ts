import {
  Activity,
  BookOpen,
  Bot,
  Camera,
  ChartLine,
  ClipboardList,
  Crown,
  Dumbbell,
  FileText,
  History,
  House,
  Images,
  Plus,
  Ruler,
  Salad,
  Scale,
  Settings,
  Soup,
  Trophy,
  Utensils,
  UtensilsCrossed,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
}

export interface NavSection {
  label: string;
  items: NavItem[];
}

export const primaryNav: NavItem = { label: "Dashboard", href: "/dashboard", icon: House };

export const navSections: NavSection[] = [
  {
    label: "Nutrition",
    items: [
      { label: "Food diary", href: "/nutrition", icon: BookOpen },
      { label: "Add food", href: "/nutrition/add", icon: Plus },
      { label: "Scan food", href: "/nutrition/scan", icon: Camera },
      { label: "Saved meals", href: "/nutrition/meals", icon: UtensilsCrossed },
      { label: "Nutrition trends", href: "/nutrition/analytics", icon: ChartLine },
    ],
  },
  {
    label: "Training",
    items: [
      { label: "Today's workout", href: "/workouts/today", icon: Dumbbell },
      { label: "Workout plans", href: "/workouts/plans", icon: ClipboardList },
      { label: "Exercise library", href: "/workouts/exercises", icon: Activity },
      { label: "History", href: "/workouts/history", icon: History },
      { label: "Personal records", href: "/workouts/records", icon: Trophy },
    ],
  },
  {
    label: "Progress",
    items: [
      { label: "Weight", href: "/progress/weight", icon: Scale },
      { label: "Measurements", href: "/progress/measurements", icon: Ruler },
      { label: "Progress photos", href: "/progress/photos", icon: Images },
      { label: "Progress trends", href: "/progress/analytics", icon: ChartLine },
      { label: "Reports", href: "/progress/reports", icon: FileText },
    ],
  },
  {
    label: "More",
    items: [
      { label: "FitCoach AI", href: "/coach", icon: Bot },
      { label: "Meal plans", href: "/meal-plans", icon: Salad },
      { label: "Premium", href: "/premium", icon: Crown },
      { label: "Settings", href: "/settings/profile", icon: Settings },
    ],
  },
];

/** Bottom tab bar on phones; the centre slot is the quick-add button. */
export const mobileTabs: NavItem[] = [
  { label: "Home", href: "/dashboard", icon: House },
  { label: "Food", href: "/nutrition", icon: Utensils },
  { label: "Train", href: "/workouts/today", icon: Dumbbell },
  { label: "Coach", href: "/coach", icon: Bot },
];

export const quickAddActions: (NavItem & { hint: string })[] = [
  { label: "Search food", href: "/nutrition/add", icon: Soup, hint: "Find a dish and log a portion" },
  { label: "Scan a meal", href: "/nutrition/scan", icon: Camera, hint: "Photograph your plate" },
  { label: "Start workout", href: "/workouts/today", icon: Dumbbell, hint: "Log sets as you train" },
  { label: "Log weight", href: "/progress/weight", icon: Scale, hint: "Add today's weigh-in" },
];

export const settingsNav: NavItem[] = [
  { label: "Profile", href: "/settings/profile", icon: Settings },
  { label: "Targets", href: "/settings/goals", icon: Scale },
  { label: "Account & security", href: "/settings/account", icon: Settings },
];
