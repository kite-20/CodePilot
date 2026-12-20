import java.util.*;

public final class ConcertTest {
    public static void main(String[] args) {
        Object actual0 = Concert.remaining(20,3,3);
        if (!Objects.equals(actual0, 2)) {
            throw new AssertionError("Concert case 0: expected " + 2 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
