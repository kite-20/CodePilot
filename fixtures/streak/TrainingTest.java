import java.util.*;

public final class TrainingTest {
    public static void main(String[] args) {
        Object actual0 = Training.longest(new boolean[]{false,true,true});
        if (!Objects.equals(actual0, 2)) {
            throw new AssertionError("Training case 0: expected " + 2 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
