import java.util.*;

final class Attendance {
    static int visitors(List<String> scans) {
        Set<String> ids = new HashSet<>();
        for (String scan : scans) {
            if (!scan.isBlank()) ids.add(scan);
        }
        return ids.size();
    }
}
