import { NavLink, Outlet } from 'react-router'

/**
 * The frame around every page: top bar with navigation, then the current
 * page. <Outlet /> is where React Router renders the page for the URL.
 * NavLink adds the "active" class to the link of the current section.
 */
export function Layout() {
  return (
    <>
      <header className="topbar">
        <NavLink to="/incidents" className="topbar__brand">
          OpsPilot AI
        </NavLink>
        <nav aria-label="Main">
          <NavLink to="/incidents">Incidents</NavLink>
          <NavLink to="/knowledge">Knowledge</NavLink>
          <NavLink to="/status">System status</NavLink>
        </nav>
      </header>
      <main className="page">
        <Outlet />
      </main>
    </>
  )
}
