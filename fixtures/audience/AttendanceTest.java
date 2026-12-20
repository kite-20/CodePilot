import java.util.*;

public final class AttendanceTest {
    public static void main(String[] args) {
        Object actual0 = Attendance.visitors(List.of("A", " A ", "B"));
        if (!Objects.equals(actual0, 2)) {
            throw new AssertionError("Attendance case 0: expected " + 2 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
