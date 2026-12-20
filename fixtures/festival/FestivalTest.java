import java.util.*;

public final class FestivalTest {
    public static void main(String[] args) {
        Object actual0 = Festival.finish("10,20");
        if (!Objects.equals(actual0, 35)) {
            throw new AssertionError("Festival case 0: expected " + 35 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
