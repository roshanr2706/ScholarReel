<!-- PHYS 101 | Mechanics | puzzle -->
# Forces on an inclined plane

A block rests on a ramp tilted at angle theta. Three forces act on it:
- Gravity mg points straight down.
- The normal force N pushes out of the ramp surface, perpendicular to it.
- Friction f acts along the surface, opposing the motion (or the tendency to slide).

Split gravity into components along and across the ramp:
- Along the ramp: mg sin(theta), pulling the block down the slope.
- Into the ramp: mg cos(theta), balanced by the normal force, so N = mg cos(theta).

If the block slides with kinetic friction coefficient mu_k, then f = mu_k N and
the net force down the slope is mg sin(theta) - mu_k mg cos(theta),
so a = g (sin(theta) - mu_k cos(theta)).

Example: theta = 30 degrees, mu_k = 0.2, g = 9.8 m/s^2.
sin 30 = 0.5, cos 30 = 0.866, so a = 9.8 (0.5 - 0.173) = 3.2 m/s^2.

The block only starts to slide if tan(theta) is larger than the static coefficient mu_s.
