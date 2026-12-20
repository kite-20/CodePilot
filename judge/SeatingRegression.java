import java.util.*;

public final class SeatingRegression {
    public static void main(String[] args) {
        Object actual0 = Seating.row(1);
        if (!Objects.equals(actual0, 0)) {
            throw new AssertionError("Seating case 0: expected " + 0 + ", got " + actual0);
        }
        Object actual1 = Seating.row(13);
        if (!Objects.equals(actual1, 1)) {
            throw new AssertionError("Seating case 1: expected " + 1 + ", got " + actual1);
        }
        Object actual2 = Seating.row(24);
        if (!Objects.equals(actual2, 1)) {
            throw new AssertionError("Seating case 2: expected " + 1 + ", got " + actual2);
        }
        Object actual3 = Seating.row(25);
        if (!Objects.equals(actual3, 2)) {
            throw new AssertionError("Seating case 3: expected " + 2 + ", got " + actual3);
        }
        Object actual4 = Seating.row(120);
        if (!Objects.equals(actual4, 9)) {
            throw new AssertionError("Seating case 4: expected " + 9 + ", got " + actual4);
        }
        System.out.println("PASS regression");
    }
}
