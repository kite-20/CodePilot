import java.util.*;

final class RouteText {
    static String render(List<String> stops) {
        return String.join("/", stops);
    }
}
