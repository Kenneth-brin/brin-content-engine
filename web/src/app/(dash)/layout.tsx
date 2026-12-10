import { AppShell } from "@/components/dashboard/app-shell";

// Every signed-in page: the header and the section navigation. Each page checks the session itself.
export default function DashLayout({ children }: LayoutProps<"/">) {
  return <AppShell>{children}</AppShell>;
}
