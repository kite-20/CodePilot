import java.util.*;

final class Itinerary {
    static String back(String[] stops) {
        return RouteText.render(Planner.reverse(stops));
    }
}
