import java.util.*;

public final class ConcertRegression {
    public static void main(String[] args) {
        Object actual0 = Concert.remaining(12,2,4);
        if (!Objects.equals(actual0, 2)) {
            throw new AssertionError("Concert case 0: expected " + 2 + ", got " + actual0);
        }
        Object actual1 = Concert.remaining(20,0,5);
        if (!Objects.equals(actual1, 0)) {
            throw new AssertionError("Concert case 1: expected " + 0 + ", got " + actual1);
        }
        Object actual2 = Concert.remaining(7,7,1);
        if (!Objects.equals(actual2, 0)) {
            throw new AssertionError("Concert case 2: expected " + 0 + ", got " + actual2);
        }
        Object actual3 = Concert.remaining(5,1,9);
        if (!Objects.equals(actual3, 4)) {
            throw new AssertionError("Concert case 3: expected " + 4 + ", got " + actual3);
        }
        System.out.println("PASS regression");
    }
}
