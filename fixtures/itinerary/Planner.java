import java.util.*;

final class Planner {
    static List<String> reverse(String[] stops) {
        List<String> result = new ArrayList<>();
        for (String stop : stops) result.add(stop);
        return result;
    }
    static List<String> direct(String[] stops) { return Arrays.asList(stops); }
}
